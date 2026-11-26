from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import now, transaction
from app.integrations.checkout import checksum
from app.integrations.dataforseo import parse
from app.integrations.registry import PROVIDERS
from app.main import app
from app.models import User
from app.models.commerce import Checkout, CreditEvent, CreditHold, CreditLot, Invoice, Settlement, Subscription
from app.services.billing import lock_budgets
from app.services.credits import sync_due
from conftest import approved_prompt, project, sign_in
from test_workflows import API, SAMPLE, quote, run


def make_admin(client):
    user = sign_in(client, "billing-operator@example.com")
    with transaction() as db:
        db.get(User, user["id"]).super_admin = True


def wallet_invoice(client, org_id, amount=25):
    offer = client.get(API + "/pricing").json()["top_up"]
    path = f"{API}/billing/workspaces/{org_id}"
    body = {"amount_usd": amount, "expected_credits": offer["credits_per_usd"] * amount, "request_id": str(uuid4())}
    response = client.post(path + "/top-ups", json=body)
    assert response.status_code == 201, response.text
    return response.json(), body


def test_catalog_currency_conversion_and_credit_calculation(client):
    with TestClient(app) as operator:
        make_admin(operator)
        assert operator.put(API + "/admin/billing/exchange-rates/JPY", json={"rate": "149.7"}).status_code == 200
    offers = client.get(API + "/pricing?currency=JPY").json()
    assert offers["exchange"]["source"] == "Operator rate"
    assert offers["exchange"]["rate"] == "149.7"
    assert offers["top_up"] == {"min_usd": 10, "max_usd": 1000, "credits_per_usd": 20}
    assert "plans" not in offers
    assert offers["settlement_currencies"] == ["USD"]
    response = client.post(API + "/pricing/calculator", json={"brands": 1, "prompts": 10,
                           "platforms": ["chatgpt", "claude"], "runs": 5})
    assert response.json()["answers"] == 100
    assert response.json()["credits"] == 250
    assert response.json()["estimated_usd"] == 13


def test_manual_invoice_activation_is_idempotent_and_tenant_scoped(client, provider_settings, monkeypatch):
    monkeypatch.setattr(provider_settings, "enforce_customer_credits", True)
    monkeypatch.setattr(PROVIDERS["dataforseo"], "submit", lambda line, tag: parse(SAMPLE, "live"))
    sign_in(client)
    org, workspace = project(client)
    prompt = approved_prompt(client, workspace["id"])
    path = f"{API}/billing/workspaces/{org['id']}"
    invoice, body = wallet_invoice(client, org["id"])
    assert client.post(path + "/top-ups", json=body).json()["id"] == invoice["id"]
    for invalid in (9, 1001, 23.5):
        assert client.post(path + "/top-ups", json={**body, "amount_usd": invalid}).status_code == 422
    assert client.post(path + "/top-ups", json={**body, "request_id": str(uuid4())}).status_code == 409
    assert client.get(path).json()["wallet"]["available"] == 0
    assert client.get(path + "/invoices/" + invoice["id"] + "/pdf").content.startswith(b"%PDF")
    assert client.post(path + "/invoices/" + invoice["id"] + "/checkout").status_code == 503
    assert client.post(API + "/admin/billing/invoices/" + invoice["id"] + "/confirm",
                       json={"currency": "USD", "amount_minor": 2500, "reference": "TEST-ONLY", "received_on": now().date().isoformat(),
                             "confirmed": True}).status_code == 403

    with TestClient(app) as other:
        sign_in(other, "other-billing@example.com")
        assert other.get(path).status_code == 404
        assert other.get(path + "/invoices/" + invoice["id"] + "/pdf").status_code == 404
        assert other.post(path + "/top-ups", json=body).status_code == 404

    with TestClient(app) as operator:
        make_admin(operator)
        confirm = API + "/admin/billing/invoices/" + invoice["id"] + "/confirm"
        assert operator.put(API + "/admin/billing/wallet-rate", json={"credits_per_usd": 30}).status_code == 200
        payment = {"currency": "USD", "amount_minor": 2500, "reference": "TEST-BANK-01",
                   "received_on": now().date().isoformat(), "confirmed": True}
        assert operator.post(confirm, json={**payment, "amount_minor": 2800}).status_code == 409
        first = operator.post(confirm, json=payment)
        assert first.status_code == 200, first.text
        assert operator.post(confirm, json=payment).json()["id"] == first.json()["id"]
        finance = operator.get(API + "/admin/billing/financials").json()
        assert finance["credits_purchased"] == 500
        assert finance["collected_usd_minor"] == 2500

    billing = client.get(path).json()
    assert billing["active"] is None and billing["wallet"]["available"] == 500
    assert client.post(path + "/top-ups", json=body).json()["id"] == invoice["id"]
    assert client.post(path + "/top-ups", json={**body, "request_id": str(uuid4())}).status_code == 409
    assert client.get(f"{API}/usage/{org['id']}").status_code == 403
    estimate = quote(client, workspace["id"], prompt_ids=[prompt["id"]])
    assert estimate["credits_required"] == 2 and estimate["ceiling_usd"] is None
    approval = run(client, workspace["id"], estimate)
    assert approval.status_code == 202, approval.text
    assert run(client, workspace["id"], estimate).json()["id"] == approval.json()["id"]
    assert client.get(path).json()["wallet"]["available"] == 498
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(Settlement)) == 1
        assert db.scalar(select(CreditHold)).state == "spent"
        assert db.scalar(select(func.count()).select_from(CreditEvent).where(CreditEvent.kind == "spent")) == 1
        lock_budgets(db)
        lot = db.scalar(select(CreditLot).where(CreditLot.source_key == f"invoice:{invoice['id']}"))
        assert lot.expires_at is None and lot.subscription_id is None
        lot.created_at = now() - timedelta(days=800)
        sync_due(db, org["id"])
    assert client.get(path).json()["wallet"]["available"] == 498
    next_invoice, _ = wallet_invoice(client, org["id"], 10)
    assert next_invoice["credit_amount"] == 300
    assert client.post(path + "/top-ups/" + next_invoice["id"] + "/withdraw").json()["status"] == "void"
    maximum, _ = wallet_invoice(client, org["id"], 1000)
    assert maximum["credit_amount"] == 30000


def test_admin_can_search_and_adjust_any_wallet(client):
    sign_in(client)
    org, _ = project(client)
    adjustment = {"org_id": org["id"], "amount": 250, "reference": "support-001"}
    assert client.post(API + "/admin/billing/credits", json=adjustment).status_code == 403
    with TestClient(app) as operator:
        make_admin(operator)
        index = operator.get(API + "/admin/billing/workspace-list", params={"q": "owner@example.com"})
        assert [row["id"] for row in index.json()] == [org["id"]]
        path = API + "/admin/billing/credits"
        assert operator.post(path, json=adjustment).json()["available"] == 250
        assert operator.post(path, json=adjustment).json()["available"] == 250
        assert operator.post(path, json={**adjustment, "amount": 300}).status_code == 409
        correction = {**adjustment, "amount": -40, "reference": "support-002"}
        assert operator.post(path, json=correction).json()["available"] == 210
        assert operator.post(path, json=correction).json()["available"] == 210
        assert operator.post(path, json={**correction, "amount": -211, "reference": "support-003"}).status_code == 409
        details = operator.get(API + f"/admin/billing/workspaces/{org['id']}/wallet").json()
        assert details["wallet"]["available"] == 210
        assert sorted(row["amount"] for row in details["activity"]) == [-40, 250]


def test_new_accounts_see_the_welcome_tour_until_dismissed(client):
    user = sign_in(client)
    assert user["welcome_tour_pending"] is True
    assert client.get(API + "/auth/me").json()["welcome_tour_pending"] is True
    assert client.post(API + "/auth/welcome-tour/dismiss").status_code == 200
    assert client.get(API + "/auth/me").json()["welcome_tour_pending"] is False


def test_hosted_payment_requires_two_switches_and_verified_capture(client, monkeypatch):
    sign_in(client)
    org, _ = project(client)
    invoice, _ = wallet_invoice(client, org["id"])
    checkout = f"{API}/billing/workspaces/{org['id']}/invoices/{invoice['id']}/checkout"
    settings = get_settings()
    calls = []

    def fake_inquiry(merchant, identifier):
        calls.append(identifier)
        state = "capturesuccess" if len(calls) > 1 else "authorizationsuccess"
        return {"paymentId": identifier, "merchantTransactionId": reference, "amount": "25.00",
                "currency": "USD", "status": state, "transactionStatus": "Y"}

    monkeypatch.setattr("app.api.checkout.inquiry", fake_inquiry)
    monkeypatch.setattr("app.api.checkout.client_ip", lambda request: "127.0.0.1")
    assert client.post(checkout).status_code == 503
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(Checkout)) == 0

    for key, value in {"payments_enabled": True, "payment_gateway_origin": "https://checkout.example.com",
                       "payment_public_api_url": "https://api.example.com", "payment_gateway_member_id": "fixture",
                       "payment_gateway_signing_key": "fixture-signing-key", "payment_gateway_route_type": "fixture-route"}.items():
        monkeypatch.setattr(settings, key, value)
    assert client.post(checkout).status_code == 503
    with TestClient(app) as operator:
        make_admin(operator)
        policy = operator.put(API + "/admin/billing/payment-policy", json={"armed": True})
        assert policy.status_code == 200 and policy.json()["available"] is True
        entry = client.post(checkout)
        assert entry.status_code == 200, entry.text
        data = entry.json()
        assert data["forward_url"] == "https://checkout.example.com/transaction/Checkout"
        assert settings.payment_gateway_signing_key not in entry.text
        reference = data["fields"]["merchantTransactionId"]
        values = {"paymentId": "123456", "merchantTransactionId": reference, "amount": "25.00",
                  "transactionStatus": "Y", "checksum": "0" * 32}
        route = API + "/billing/gateway/notify/" + reference
        assert client.post(route, data=values).status_code == 400
        assert not calls
        values["checksum"] = checksum("123456", reference, "25.00", "Y", settings.payment_gateway_signing_key)
        assert client.post(route, data=values).status_code == 200
        with transaction() as db:
            assert db.get(Invoice, invoice["id"]).status == "open"
        assert client.post(route, data=values).status_code == 200
        assert client.post(route, data=values).status_code == 200
        assert operator.put(API + "/admin/billing/payment-policy", json={"armed": False}).json()["available"] is False
        assert client.post(route, data=values).status_code == 503
    assert len(calls) == 3
    with transaction() as db:
        assert db.scalar(select(func.count()).select_from(Settlement)) == 1
        assert db.get(Invoice, invoice["id"]).status == "paid"
        assert db.scalar(select(CreditLot)).remaining == 500
