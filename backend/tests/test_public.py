from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.database import transaction
from app.integrations.dataforseo import ProviderResult
from app.integrations.registry import PROVIDERS
from app.main import app
from app.models import Job, Usage
from test_crawler import fake_crawl

CHECK = "/api/v1/public/checks"


def test_optional_public_visibility_is_budgeted_and_deduplicated(client, provider_settings, monkeypatch):
    provider_settings.enable_public_free_checker = True
    provider_settings.enable_public_paid_checker = True
    provider_settings.public_checker_daily_api_spend_usd = 0.004
    monkeypatch.setattr("app.services.work.crawl", fake_crawl)
    sent = []

    def submit(line, tag):
        sent.append(line)
        return ProviderResult("complete", {"status_code": 20000, "tasks": [{"id": "public-fixture", "status_code": 20000,
              "result": [{"model": "test-model", "items": [{"type": "chat_gpt_text",
                            "markdown": "1. Acme is useful.\n2. Alternative"}]}]}]}, "public-fixture", 4000)

    monkeypatch.setattr(PROVIDERS["dataforseo"], "submit", submit)
    body = {"website": "example.com", "brand": "Acme", "email": "someone@example.com", "include_visibility": True}
    assert client.get(CHECK + "/config").json()["paid_samples"]
    valid = client.post(CHECK, json=body)
    assert valid.status_code == 202, valid.text
    first = client.get(CHECK + "/" + valid.json()["id"]).json()
    assert first["status"] == "complete"
    assert first["data"]["visibility"]["samples"] == 1
    assert first["data"]["visibility"]["score"] == 100
    assert len(sent) == 1 and sent[0]["endpoint"].endswith("llm_scraper/live/advanced")
    second = client.post(CHECK, json=body)
    assert second.json()["id"] == valid.json()["id"] and len(sent) == 1
    other = client.post(CHECK, json={**body, "website": "example.net"})
    assert other.status_code == 202
    result = client.get(CHECK + "/" + other.json()["id"]).json()
    assert "daily collection budget" in result["data"]["visibility_error"]
    assert len(sent) == 1
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == 1
        assert db.scalar(select(func.count()).select_from(Usage)) == 1


def test_public_audit_captcha_cannot_be_skipped(client, provider_settings, monkeypatch):
    provider_settings.enable_public_free_checker = True
    provider_settings.turnstile_secret_key = "fixture-secret"
    provider_settings.turnstile_site_key = "fixture-sitekey"
    body = {"website": "example.com", "brand": "Acme"}
    assert client.get(CHECK + "/config").json()["captcha_site_key"] == "fixture-sitekey"
    res = client.post(CHECK, json=body)
    assert res.status_code == 422 and "verification challenge" in res.json()["detail"]
