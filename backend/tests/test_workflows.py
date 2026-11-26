from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import now, transaction
from app.integrations.dataforseo import ProviderError, ProviderResult, normalize, parse
from app.integrations.registry import PROVIDERS
from app.main import app
from app.models import Estimate, Job, Organization, Project, Response, Schedule, Usage, User
from app.services.billing import approve
from app.services.scheduling import next_run, schedule_due
from app.workers.celery import enqueue
from conftest import approved_prompt, project, sign_in

API = "/api/v1"
SAMPLE = {"status_code": 20000, "cost": 0.002, "tasks": [{"id": "test-task-123", "status_code": 20000, "result": [{
    "model_name": "test-model", "input_tokens": 11, "output_tokens": 24, "items": [{"type": "message", "sections": [
        {"type": "text", "text": "Sample recommendations:\n\n1. Acme is an excellent choice.\n2. Rival is reliable.\nSee https://example.org/text.",
         "annotations": [{"url": "https://example.com/products?utm_source=test", "title": "Acme product"}]}]}]}]}]}


def quote(client, pid, platforms=("chatgpt",), **overrides):
    response = client.post(f"{API}/projects/{pid}/estimates", json={"platforms": platforms, **overrides})
    assert response.status_code == 201, response.text
    return response.json()


def run(client, pid, estimate):
    return client.post(f"{API}/projects/{pid}/runs", json={"estimate_id": estimate["id"], "authorized": True})


def test_auth_csrf_and_sessions(client):
    assert client.get(API + "/organizations").status_code == 401
    user = sign_in(client)
    assert client.cookies.get("signalbase_session")
    assert client.get(API + "/auth/me").json()["id"] == user["id"]
    assert client.post(API + "/organizations", json={"name": "Test"}, headers={"X-CSRF-Token": "bad"}).status_code == 403
    client.headers.pop("X-CSRF-Token")
    assert client.post(API + "/organizations", json={"name": "Test"}).status_code == 403
    client.headers["X-CSRF-Token"] = user["csrf"]
    assert client.post(API + "/auth/logout").status_code == 200
    assert client.get(API + "/auth/me").status_code == 401


def test_isolation_and_team_grants(client):
    sign_in(client)
    org, workspace = project(client)
    pid = workspace["id"]
    assert client.post(f"{API}/organizations/{org['id']}/invitations", json={"email": "colleague@example.com", "role": "viewer"}).status_code == 201
    invitation = client.post(f"{API}/organizations/{org['id']}/invitations", json={"email": "colleague@example.com", "role": "viewer"}).json()
    token = invitation["accept_url"].split("?token=")[1]
    with TestClient(app) as teammate:
        sign_in(teammate, "colleague@example.com")
        assert teammate.get(f"{API}/projects/{pid}").status_code == 404
        assert teammate.post(API + "/auth/accept-invitation", json={"token": token}).status_code == 200
        assert teammate.get(f"{API}/visibility/{pid}").status_code == 404
        members = client.get(f"{API}/organizations/{org['id']}/members").json()
        member = next(row for row in members if row["email"] == "colleague@example.com")
        path = f"{API}/organizations/{org['id']}/members/{member['id']}/projects"
        assert client.put(path, json={"project_ids": ["unrelated-project"]}).status_code == 422
        assert client.put(path, json={"project_ids": [pid]}).status_code == 200
        assert teammate.get(f"{API}/visibility/{pid}").status_code == 200
        assert teammate.post(f"{API}/audits/{pid}").status_code == 403
    with TestClient(app) as stranger:
        sign_in(stranger, "stranger@example.com")
        assert stranger.get(f"{API}/reports/{pid}").status_code == 404
        assert stranger.get(f"{API}/jobs/{pid}").status_code == 404
        assert stranger.get(f"{API}/admin/overview").status_code == 403


def test_invitation_grants_access_and_cannot_be_reused(client):
    sign_in(client)
    org, workspace = project(client)
    _, other_workspace = project(client)
    path = f"{API}/organizations/{org['id']}"
    body = {"email": "invited@example.com", "role": "viewer", "project_ids": [workspace["id"]]}
    assert client.post(path + "/invitations", json={**body, "project_ids": [other_workspace["id"]]}).status_code == 422
    invited = client.post(path + "/invitations", json=body)
    assert invited.status_code == 201, invited.text
    token = invited.json()["accept_url"].split("?token=")[1]
    pending = client.get(path + "/invitations").json()
    assert len(pending) == 1 and pending[0]["project_ids"] == [workspace["id"]]
    assert "token" not in client.get(path + "/invitations").text
    assert client.post(API + "/auth/accept-invitation", json={"token": token}).status_code == 400
    with TestClient(app) as teammate:
        sign_in(teammate, body["email"])
        assert teammate.post(API + "/auth/accept-invitation", json={"token": token}).json()["organization_id"] == org["id"]
        assert teammate.post(API + "/auth/accept-invitation", json={"token": token}).status_code == 400
        assert teammate.get(f"{API}/projects/{workspace['id']}").status_code == 200
        assert teammate.get(f"{API}/projects/{other_workspace['id']}").status_code == 404
        assert teammate.get(path + "/invitations").status_code == 403
        assert teammate.post(f"{API}/audits/{workspace['id']}").status_code == 403
    assert client.get(path + "/invitations").json() == []
    assert client.post(path + "/invitations", json=body).status_code == 409


def test_revoked_invitation_cannot_be_accepted(client):
    sign_in(client)
    org, _ = project(client)
    path = f"{API}/organizations/{org['id']}/invitations"
    emailed = client.post(path, json={"email": "revoked@example.com", "role": "member"})
    token = emailed.json()["accept_url"].split("?token=")[1]
    pending = client.get(path).json()[0]
    assert client.delete(path + "/" + pending["id"]).status_code == 200
    assert client.get(path).json() == []
    with TestClient(app) as teammate:
        sign_in(teammate, "revoked@example.com")
        assert teammate.post(API + "/auth/accept-invitation", json={"token": token}).status_code == 400
        assert teammate.get(API + "/organizations").json() == []


def test_zero_spend_default(client, monkeypatch):
    def unexpected(*args):
        pytest.fail("Provider unexpectedly called")
    import pytest
    monkeypatch.setattr(PROVIDERS["dataforseo"], "submit", unexpected)
    sign_in(client)
    org, workspace = project(client)
    pid = workspace["id"]
    assert client.get(f"{API}/visibility/{pid}").json()["metrics"]["score"] is None
    assert client.get(f"{API}/monitoring/{pid}").json() == {"schedule": None, "operator_enabled": False}
    p = approved_prompt(client, pid)
    quote_response = quote(client, pid, method="consumer_interface")
    assert not quote_response["ready"] and "disabled" in quote_response["reason"]
    assert run(client, pid, quote_response).status_code == 503
    assert client.get(f"{API}/usage/{org['id']}").json()["requests"] == 0
    schedule_due()


def test_missing_credentials_message(client, provider_settings):
    provider_settings.dataforseo_login = ""
    sign_in(client)
    _, workspace = project(client)
    approved_prompt(client, workspace["id"])
    result = quote(client, workspace["id"])
    assert result["ready"] is False and "credentials" in result["reason"]


def test_paid_collection_scoring_and_reports(client, provider_settings, monkeypatch):
    calls = []

    def submit(line, tag):
        calls.append((line, tag))
        if line["platform"] == "claude":
            return ProviderResult("failed", {"status_code": 40001}, "test-failure-123", 0)
        return parse(SAMPLE, "live")

    monkeypatch.setattr(PROVIDERS["dataforseo"], "submit", submit)
    sign_in(client)
    org, workspace = project(client)
    pid = workspace["id"]
    approved_prompt(client, pid)
    assert client.post(f"{API}/competitors/{pid}", json={"name": "Rival", "domain": "rival.example"}).status_code == 201
    estimate = quote(client, pid, ("chatgpt", "claude"))
    assert estimate["ready"] and estimate["ceiling_usd"] == 0.02
    assert not calls
    approval = run(client, pid, estimate)
    assert approval.status_code == 202, approval.text
    job = client.get(f"{API}/jobs/{pid}/{approval.json()['id']}").json()
    assert job["status"] == "partial", job
    assert run(client, pid, estimate).json()["id"] == job["id"]
    assert len(calls) == 2
    dashboard = client.get(f"{API}/visibility/{pid}").json()
    assert dashboard["metrics"]["score"] == 100
    assert dashboard["metrics"]["valid_responses"] == 1
    assert dashboard["metrics"]["failed_responses"] == 1
    assert dashboard["metrics"]["citation_rate"] == 100
    assert dashboard["metrics"]["share_of_voice"] == 50
    assert dashboard["metrics"]["average_position"] == 1
    assert dashboard["competitors"][0]["average_position"] == 2
    assert dashboard["domains"][0]["domain"] in {"example.com", "example.org"}
    assert client.get(f"{API}/visibility/{pid}?method=consumer_interface").json()["metrics"]["score"] is None
    order = client.get(f"{API}/ai-responses/{pid}?brand_detected=true&cited=true").json()
    assert len(order["items"]) == 1
    response = order["items"][0]
    detail = client.get(f"{API}/ai-responses/{pid}/{response['id']}").json()
    assert detail["collection"]["task_id"] == "test-task-123"
    assert {item["url"] for item in detail["citations"]} == {"https://example.com/products", "https://example.org/text"}
    assert client.get(f"{API}/usage/{org['id']}").json()["monthly_usd"] == 0.002
    cached = quote(client, pid)
    assert cached["executions"] == 0 and cached["cached"] == 1
    assert run(client, pid, cached).json()["status"] == "complete"
    report = client.post(f"{API}/reports/{pid}", json={"title": "November visibility"}).json()
    rid = report["id"]
    for format, magic in [("csv", b"\xef\xbb\xbf"), ("pdf", b"%PDF"), ("xlsx", b"PK")]:
        exported = client.get(f"{API}/reports/{pid}/{rid}/download/{format}")
        assert exported.status_code == 200 and exported.content.startswith(magic), exported.text[:200]
    share = client.post(f"{API}/reports/{pid}/{rid}/share").json()
    with TestClient(app) as public:
        path = f"{API}/shared-reports/{share['token']}/csv"
        assert public.get(path).status_code == 200
        assert client.delete(f"{API}/reports/{pid}/{rid}/share/{share['share_id']}").status_code == 200
        assert public.get(path).status_code == 404
    assert len(calls) == 2


def test_uncertain_submission_is_never_retried(client, provider_settings, monkeypatch):
    calls = []

    def uncertain(line, tag):
        calls.append(tag)
        raise ProviderError("Connection ended before an acknowledgment.", uncertain=True)

    monkeypatch.setattr(PROVIDERS["dataforseo"], "submit", uncertain)
    sign_in(client)
    org, workspace = project(client)
    pid = workspace["id"]
    approved_prompt(client, pid)
    value = quote(client, pid)
    job = run(client, pid, value).json()
    assert client.get(f"{API}/jobs/{pid}/{job['id']}").json()["status"] == "uncertain"
    enqueue(job["id"])
    assert len(calls) == 1
    assert client.get(f"{API}/usage/{org['id']}").json()["monthly_usd"] == 0.01


def test_concurrent_budget_reservations(client, provider_settings):
    provider_settings.max_daily_api_spend_usd = 0.01
    user = sign_in(client)
    org, workspace = project(client)
    pid = workspace["id"]
    approved_prompt(client, pid)
    first = quote(client, pid, ("chatgpt",))
    second = quote(client, pid, ("gemini",))
    barrier = Barrier(2)

    def approve_one(estimate):
        try:
            with transaction() as db:
                row, owner = db.get(Project, pid), db.get(Organization, org["id"])
                barrier.wait(timeout=10)
                return approve(db, row, owner, user["id"], estimate["id"]).id
        except HTTPException as error:
            return error.status_code

    with ThreadPoolExecutor(2) as executor:
        outcomes = list(executor.map(approve_one, [first, second]))
    assert outcomes.count(409) == 1 and sum(isinstance(item, str) for item in outcomes) == 1, outcomes
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(Usage)) == 1


def test_schedule_creates_only_one_due_job(client, provider_settings):
    provider_settings.enable_scheduled_monitoring = True
    sign_in(client)
    _, workspace = project(client)
    pid = workspace["id"]
    approved_prompt(client, pid)
    auth = quote(client, pid, force_refresh=True)
    body = {"frequency": "weekly", "time_zone": "Asia/Kolkata", "local_hour": 9, "enabled": True, "authorized": True, "estimate_id": auth["id"]}
    configured = client.put(f"{API}/monitoring/{pid}", json=body)
    assert configured.status_code == 200, configured.text
    assert configured.json()["schedule"]["enabled"] is True
    with transaction() as db:
        db.scalar(select(Schedule)).next_at = now() - timedelta(seconds=20)
    schedule_due()
    schedule_due()
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(Job).where(Job.kind == "monitoring")) == 1
    assert next_run(datetime(2026, 11, 25, 7), "Asia/Kolkata", "daily", 9, 1) == datetime(2026, 11, 26, 3, 30)


def test_scraper_normalizer():
    raw = {"tasks": [{"result": [{"model": "gemini", "items": [{"type": "gemini_text", "markdown": "A source.",
        "sources": [{"url": "https://evidence.example/articles?utm_source=foo", "title": "Source"}]}]}]}]}
    data = normalize(raw, "consumer_interface")
    assert data["answer"] == "A source."
    assert data["model"] == "gemini"
    assert data["citations"] == [{"url": "https://evidence.example/articles", "domain": "evidence.example", "title": "Source", "kind": "provider"}]
