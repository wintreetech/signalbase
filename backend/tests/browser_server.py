"""Isolated application server for browser tests. Never calls a paid provider."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

directory = TemporaryDirectory(prefix="signalbase-browser-")
os.environ.update(APP_ENV="test", DATABASE_URL=f"sqlite:///{Path(directory.name, 'browser.sqlite').as_posix()}",
                  QUEUE_MODE="inline", CORS_ORIGINS="http://localhost:3001", FRONTEND_URL="http://localhost:3001",
                  ENABLE_PAID_API_CALLS="true", ENABLE_SCHEDULED_MONITORING="false", ENABLE_PUBLIC_FREE_CHECKER="false",
                  DATAFORSEO_LOGIN="test-fixture", DATAFORSEO_PASSWORD="test-fixture", DATAFORSEO_CHATGPT_MODEL="test-model",
                  DATAFORSEO_CLAUDE_MODEL="test-model", DATAFORSEO_GEMINI_MODEL="test-model", MODEL_CEILING_USD="0.01",
                  OPENAI_ENABLED="false", SMTP_HOST="", SMTP_FROM_EMAIL="", SECURE_COOKIES="false",
                  PAYMENTS_ENABLED="false", ENFORCE_CUSTOMER_CREDITS="false")

from alembic import command
from alembic.config import Config
import uvicorn

from app.integrations.dataforseo import ProviderResult
from app.integrations.registry import PROVIDERS
from app.core.database import now, transaction
from app.core.security import PASSWORDS
from app.main import app
from app.models import User
from app.models.commerce import ExchangeRate
from app.services import work


class FixtureProvider:
    def submit(self, line, tag):
        raw = {"status_code": 20000, "cost": 0.002, "tasks": [{"id": "test-" + tag, "status_code": 20000, "result": [
            {"model_name": "test-model", "items": [{"type": "message", "sections": [
                {"type": "text", "text": "1. Signal test brand is a reliable option.\n2. A competing option exists.",
                 "annotations": [{"url": "https://example.com/proof", "title": "Public evidence"}]}]}]}]}]}
        return ProviderResult("complete", raw, "test-" + tag, 2000)


def crawl_fixture(website, **kwargs):
    return {"robots_status": 200, "sitemaps": [], "ai_agents": {}, "llms_txt": False}, [
        {"url": website, "depth": 0, "status": 200, "content_hash": "fixture", "data": {
            "title": "Signal test brand tools", "headings": {"h1": ["Team CRM tools"], "h2": [], "h3": []},
            "description": "A public sample page for browser testing", "robots": "", "redirects": [],
            "canonical": website, "word_count": 85, "invalid_schema": 0, "schema": []}}]


PROVIDERS["dataforseo"] = FixtureProvider()
work.crawl = crawl_fixture
command.upgrade(Config("alembic.ini"), "head")
with transaction() as db:
    db.add(User(email="browser-operator@example.com", name="Fixture Operator",
                password_hash=PASSWORDS.hash("browser fixture operator password"), super_admin=True, verified=True))
    db.add(ExchangeRate(currency="JPY", source="manual", rate="150", observed_at=now(), fetched_at=now()))
uvicorn.run(app, host="127.0.0.1", port=8001, access_log=False)
