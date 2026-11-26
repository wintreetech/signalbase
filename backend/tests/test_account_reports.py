from base64 import b64encode
from io import BytesIO

from PIL import Image

from app.core.config import get_settings
from conftest import project, sign_in

API = "/api/v1"


def test_email_verification_and_recovery_are_single_use(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "smtp_host", "test-smtp")
    monkeypatch.setattr(settings, "smtp_from_email", "signalbase@example.com")
    links = []
    monkeypatch.setattr("app.api.auth.mail_link", lambda email, subject, route, token: links.append((route, token)))
    sign_in(client)
    assert links[0][0] == "verify-email"
    assert client.post(API + "/auth/verify-email", json={"token": links[0][1]}).status_code == 200
    assert client.post(API + "/auth/verify-email", json={"token": links[0][1]}).status_code == 400
    assert client.get(API + "/auth/me").json()["verified"] is True
    assert client.post(API + "/auth/forgot-password", json={"email": "owner@example.com"}).status_code == 200
    assert links[-1][0] == "reset-password"
    reset = {"token": links[-1][1], "password": "a new secure passphrase"}
    assert client.post(API + "/auth/reset-password", json=reset).status_code == 200
    assert client.get(API + "/auth/me").status_code == 401
    assert client.post(API + "/auth/reset-password", json=reset).status_code == 400
    assert client.post(API + "/auth/login", json={"email": "owner@example.com", "password": reset["password"]}).status_code == 200


def test_branded_pdf_and_share_metadata(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "enforce_customer_credits", True)
    sign_in(client)
    org, workspace = project(client)
    branding = f"{API}/organizations/{org['id']}/branding"
    assert client.put(branding, json={"logo": "not an image"}).status_code == 422
    logo = BytesIO()
    Image.new("RGB", (120, 60), color=(12, 30, 65)).save(logo, format="PNG")
    assert client.put(branding, json={"logo": b64encode(logo.getvalue()).decode()}).json()["has_logo"] is True
    reports = f"{API}/reports/{workspace['id']}"
    report = client.post(reports, json={"title": "Branded report"}).json()
    pdf = client.get(f"{reports}/{report['id']}/download/pdf")
    assert pdf.content.startswith(b"%PDF") and b"/Subtype /Image" in pdf.content
    shared = client.post(f"{reports}/{report['id']}/share").json()
    links = client.get(f"{reports}/{report['id']}/shares").json()
    assert links[0]["id"] == shared["share_id"] and "token" not in links[0]
