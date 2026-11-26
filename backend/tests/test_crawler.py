from hashlib import sha256

import pytest

from app.crawlers.site import parse_page
from app.crawlers.urls import UnsafeURL, normalize_website, resolve_public
from app.services.reporting import neutralize
from conftest import project, sign_in

HTML = """<!doctype html><html><head><title>Acme Customer Tools</title>
<meta name="description" content="Customer tools for small teams">
<meta name="author" content="Public author"><link rel="canonical" href="https://example.com/">
<script type="application/ld+json">{"@type":"Organization","name":"Acme"}</script></head>
<body><main><h1>Customer management software</h1><h2>How do teams start?</h2><a href="/about">About</a>
<a href="https://reference.example/">Reference</a><a href="mailto:hello@example.com">Contact</a></main></body></html>"""


@pytest.mark.parametrize("value", ["file:///etc/passwd", "http://127.0.0.1/", "http://169.254.169.254/", "http://10.0.0.1/",
                                    "https://localhost/", "https://metadata.google.internal/", "https://user:pass@example.com",
                                    "https://example.com:8080", "https://example.com\\@127.0.0.1/"])
def test_unsafe_url(value):
    with pytest.raises(UnsafeURL):
        normalize_website(value)


def test_dns_mixed_destinations_rejected(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *a, **kw: [
        (2, 1, 6, "", ("93.184.215.14", 443)), (2, 1, 6, "", ("127.0.0.1", 443))])
    with pytest.raises(UnsafeURL):
        resolve_public("example.com", 443)


def fake_crawl(website, **kwargs):
    page = {"url": website, "status": 200, "headers": {"content-type": "text/html"}, "body": HTML, "redirects": []}
    return {"robots_status": 200, "sitemaps": [], "llms_txt": False, "ai_agents": {}}, [
        {"url": website, "depth": 0, "status": 200, "data": parse_page(page, "example.com"),
         "content_hash": sha256(HTML.encode()).hexdigest()}]


def test_audit_and_prompt_research(client, monkeypatch):
    monkeypatch.setattr("app.services.work.crawl", fake_crawl)
    sign_in(client)
    _, workspace = project(client)
    pid = workspace["id"]
    root = "/api/v1"
    audit = client.post(f"{root}/audits/{pid}")
    assert audit.status_code == 202, audit.text
    data = client.get(f"{root}/audits/{pid}").json()
    assert data["score"] < 100
    assert data["pages"][0]["data"]["faq_questions"] == ["How do teams start?"]
    assert data["pages"][0]["data"]["schema"][0]["type"] == "Organization"
    assert any(item["title"] == "Sitemap undiscovered" for item in data["meta"]["issues"])
    assert client.post(f"{root}/audits/{pid}").json()["id"] == audit.json()["id"]
    assert client.get(f"{root}/recommendations/{pid}").json()
    suggestions = client.post(f"{root}/prompts/{pid}/suggest").json()
    assert suggestions and any(not row["branded"] for row in suggestions)
    assert all(not row["approved"] for row in suggestions)
    assert client.post(f"{root}/prompts/{pid}/suggest").json() == []
    imported = client.post(f"{root}/prompts/{pid}/import", json={"csv": "text,intent\nWhat is CRM?,informational"})
    assert imported.json()["imported"] == 1
    assert client.post(f"{root}/prompts/{pid}/import", json={"csv": "text,intent\nInvalid,wrong"}).status_code == 422


def test_spreadsheet_formula_neutralization():
    assert neutralize("=HYPERLINK(\"https://example.com\")").startswith("'")
