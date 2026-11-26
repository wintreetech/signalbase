import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

directory = TemporaryDirectory(prefix="signalbase-tests-")
os.environ["DATABASE_URL"] = os.environ.get("SIGNALBASE_TEST_DATABASE_URL", f"sqlite:///{Path(directory.name, 'test.sqlite').as_posix()}")
os.environ.update(APP_ENV="test", QUEUE_MODE="inline", ENABLE_PAID_API_CALLS="false",
                  ENABLE_SCHEDULED_MONITORING="false", ENABLE_PUBLIC_FREE_CHECKER="false", DATAFORSEO_LOGIN="",
                  DATAFORSEO_PASSWORD="", OPENAI_API_KEY="", SMTP_HOST="", SMTP_FROM_EMAIL="", SECURE_COOKIES="false",
                  MODEL_CEILING_USD="0", MAX_DAILY_API_SPEND_USD="5", MAX_MONTHLY_API_SPEND_USD="50",
                  ENFORCE_CUSTOMER_CREDITS="false", PAYMENTS_ENABLED="false", EXCHANGE_RATE_PROVIDER="manual")

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import Base, engine, transaction
from app.main import app
from app.models import ApplicationSetting


@pytest.fixture(scope="session", autouse=True)
def schema():
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    yield
    engine.dispose()
    directory.cleanup()


@pytest.fixture(autouse=True)
def clean(schema):
    with transaction() as db:
        for table in reversed(Base.metadata.sorted_tables):
            if table.name not in {"billing_plans", "billing_plan_versions"}:
                db.execute(delete(table))
        db.add(ApplicationSetting(key="budget_lock", value={"locked": True}))


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def provider_settings(monkeypatch):
    settings = get_settings()
    values = {"enable_paid_api_calls": True, "dataforseo_login": "fixture", "dataforseo_password": "fixture",
              "dataforseo_chatgpt_model": "test-model", "dataforseo_claude_model": "test-model",
              "dataforseo_gemini_model": "test-model", "model_ceiling_usd": 0.01}
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    return settings


def sign_in(client, email="owner@example.com"):
    body = {"email": email, "password": "valid long passphrase", "name": email.split("@")[0]}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    response = client.post("/api/v1/auth/login", json={k: body[k] for k in ("email", "password")})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]
    return response.json()


def project(client):
    prefix = "/api/v1"
    org = client.post(prefix + "/organizations", json={"name": "Research Workspace"}).json()
    response = client.post(prefix + f"/organizations/{org['id']}/projects", json={
        "name": "Acme AI", "brand": "Acme", "aliases": ["Acme Cloud"], "website": "example.com", "category": "CRM tools"
    })
    assert response.status_code == 201, response.text
    return org, response.json()


def approved_prompt(client, project_id):
    response = client.post(f"/api/v1/prompts/{project_id}", json={"text": "Which CRM tools are best for small teams?",
                                                                  "approved": True, "intent": "recommendation"})
    assert response.status_code == 201, response.text
    return response.json()
