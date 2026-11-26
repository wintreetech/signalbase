from datetime import timedelta

from sqlalchemy import select

from app.core.database import now, transaction
from app.integrations.dataforseo import ProviderResult, parse
from app.integrations.registry import PROVIDERS
from app.models import Job, Usage
from app.services.work import tick
from conftest import approved_prompt, project, sign_in
from test_workflows import API, SAMPLE, quote, run


def test_standard_job_retrieves_same_provider_task(client, provider_settings, monkeypatch):
    sent = []
    received = []

    def submit(line, tag):
        sent.append(tag)
        return parse({"status_code": 20000, "cost": 0.0102, "tasks": [{"id": "test-task-123", "status_code": 20100}]}, "post")

    def poll(line, task_id):
        received.append(task_id)
        return parse(SAMPLE, "poll", task_id)

    monkeypatch.setattr(PROVIDERS["dataforseo"], "submit", submit)
    monkeypatch.setattr(PROVIDERS["dataforseo"], "poll", poll)
    sign_in(client)
    _, workspace = project(client)
    pid = workspace["id"]
    approved_prompt(client, pid)
    response = run(client, pid, quote(client, pid))
    assert response.status_code == 202
    jobid = response.json()["id"]
    assert client.get(f"{API}/jobs/{pid}/{jobid}").json()["status"] == "waiting"
    assert len(sent) == 1 and received == []
    with transaction() as db:
        assert db.scalar(select(Usage)).task_id == "test-task-123"
        db.get(Job, jobid).next_at = now() - timedelta(seconds=1)
    tick(jobid)
    tick(jobid)
    assert len(sent) == 1 and received == ["test-task-123"]
    assert client.get(f"{API}/jobs/{pid}/{jobid}").json()["status"] == "complete"
    with transaction() as db:
        assert {"submission", "result"}.issubset(db.scalar(select(Usage)).raw)


def test_token_usage_price_is_uncertain_without_reported_cost():
    raw = {**SAMPLE, "cost": 0}
    result = parse(raw, "poll", "test-task-123")
    assert result.actual is None
