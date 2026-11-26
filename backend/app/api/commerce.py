from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response as HTTPResponse
from reportlab.pdfgen import canvas
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.projects import write_project
from app.core.config import get_settings
from app.core.database import database, now
from app.core.security import admin_user, audit, current_user, org_access, project_access, rate_limit
from app.integrations.checkout import configured_merchant, policy
from app.models import ApplicationSetting, Brand, Competitor, Invitation, Job, Membership, Organization, Project, ProjectGrant, Prompt, Recommendation, Report, Usage, User
from app.models.commerce import CreditEvent, ExchangeRate, Invoice, PlanVersion, Settlement, Subscription
from app.schemas import ProjectInput
from app.schemas.commerce import (CheckoutPolicy, Currency, CurrencyOverride, CreditTopUp, EstimateCredits, OnboardingInput,
                                  Preferences, SettlementInput, SubscriptionPolicy, WalletPurchase, WalletRate, Weights)
from app.services.billing import lock_budgets
from app.services.credits import active_subscription, add_event, grant, remove_available, sync_due, wallet
from app.services.pricing import (CURRENCIES, currency_set, digits, project_calculation,
                                  rate_for, refresh_rates, round_minor, wallet_offer, weights)
from app.services.research import save_suggestions, suggest_prompts
from app.services.subscriptions import (cancel_request, invoice_data, invoices_for, request_wallet_invoice, settle_manual,
                                        subscription_data, withdraw_invoice)
from app.utils.records import require, serialize, timestamp

router = APIRouter(tags=["Commercial operations"])


def payment_currencies(db):
    return list(dict.fromkeys([*currency_set(get_settings().manual_payment_currencies), *policy(db)["currencies"]]))


@router.get("/pricing")
def pricing(currency: Currency = "USD", db: Session = Depends(database)):
    return {"currency": currency, "currencies": CURRENCIES, "exchange": rate_for(db, currency),
            "settlement_currencies": payment_currencies(db),
            "top_up": wallet_offer(db)}


@router.post("/pricing/calculator")
def calculator(body: EstimateCredits, db: Session = Depends(database)):
    return project_calculation(db, body)


@router.put("/account/preferences")
def preferences(body: Preferences, user=Depends(current_user)):
    user.currency, user.preference_language, user.theme = body.currency, body.language, body.theme
    return body.model_dump()


@router.get("/account/onboarding")
def load_onboarding(user=Depends(current_user), db: Session = Depends(database)):
    row = db.get(ApplicationSetting, f"onboarding:{user.id}")
    return row.value if row else OnboardingInput().model_dump()


@router.put("/account/onboarding")
def save_onboarding(body: OnboardingInput, user=Depends(current_user), db: Session = Depends(database)):
    key = f"onboarding:{user.id}"
    row = db.get(ApplicationSetting, key) or ApplicationSetting(key=key)
    previous = row.value or {}
    row.value = {**body.model_dump(), "project_id": previous.get("project_id")}
    db.add(row)
    return row.value


@router.post("/account/onboarding/complete")
def finish_onboarding(body: OnboardingInput, user=Depends(current_user), db: Session = Depends(database)):
    lock_budgets(db)
    key = f"onboarding:{user.id}"
    row = db.get(ApplicationSetting, key) or ApplicationSetting(key=key)
    project_id = (row.value or {}).get("project_id")
    if project_id:
        project_access(db, user, project_id)
        return {"project_id": project_id}
    if not body.workspace.strip() or not body.brand.strip() or not body.website.strip() or not body.platforms:
        raise HTTPException(422, "Complete the workspace, brand, website, and platform fields first.")
    org = Organization(name=body.workspace.strip())
    db.add(org)
    db.flush()
    db.add(Membership(org_id=org.id, user_id=user.id, role="admin"))
    data = ProjectInput(name=body.brand, brand=body.brand, website=body.website, industry=body.industry,
                        audience=body.audience, country=body.country, language=body.language, platforms=body.platforms)
    project = Project(org_id=org.id)
    write_project(db, project, data, org)
    brand = db.scalar(select(Brand).where(Brand.project_id == project.id))
    if body.prompt.strip():
        db.add(Prompt(project_id=project.id, text=body.prompt.strip(), intent="informational", approved=False))
    for name in dict.fromkeys(body.competitors):
        db.add(Competitor(project_id=project.id, name=name, domain="", approved=True))
    if project.industry:
        save_suggestions(db, project.id, suggest_prompts(project, brand))
    row.value = {**body.model_dump(), "project_id": project.id}
    db.add(row)
    audit(db, "onboarding.complete", user.id, org.id, project.id, cadence=body.cadence)
    return {"project_id": project.id}


@router.get("/billing/workspaces/{org_id}")
def workspace_billing(org_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org, member = org_access(db, user, org_id)
    current = active_subscription(db, org.id)
    history = []
    if member.role == "admin":
        history = list(db.scalars(select(Subscription).where(Subscription.org_id == org.id)
                                  .order_by(Subscription.created_at.desc()).limit(30)))
    return {"wallet": wallet(db, org.id), "active": subscription_data(db, current) if member.role == "admin" else None,
            "plan_name": db.get(PlanVersion, current.plan_version_id).name if current else "Pay as you go",
            "history": [subscription_data(db, item) for item in history],
            "invoices": invoices_for(db, org.id) if member.role == "admin" else [],
            "checkout_available": policy(db)["available"], "checkout_currencies": policy(db)["currencies"],
            "settlement_currencies": payment_currencies(db), "top_up": wallet_offer(db)}


@router.get("/billing/workspaces/{org_id}/credits")
def credit_history(org_id: str, offset: int = 0, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id, {"admin"})
    rows = db.scalars(select(CreditEvent).where(CreditEvent.org_id == org_id).order_by(CreditEvent.created_at.desc(),
                     CreditEvent.id).offset(max(0, min(offset, 10000))).limit(51)).all()
    return {"items": [serialize(row, "id", "kind", "amount", "description", "project_id", "platform", "created_at")
                      for row in rows[:50]], "next_offset": offset + 50 if len(rows) > 50 else None}


@router.get("/workspaces/{org_id}/notifications")
def notifications(org_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org, membership = org_access(db, user, org_id)
    projects = select(Project.id).where(Project.org_id == org.id, Project.archived.is_(False))
    if membership.role != "admin":
        projects = projects.where(Project.id.in_(select(ProjectGrant.project_id).where(ProjectGrant.membership_id == membership.id)))
    entries = []
    marker_row = db.get(ApplicationSetting, f"seen:{user.id}:{org.id}")
    marker = marker_row.value.get("through", "") if marker_row else ""

    def add(identifier, title, text, stamp, target, project_id=None):
        date = timestamp(stamp)
        entries.append({"id": identifier, "title": title, "text": text, "date": date, "path": target,
                        "unread": bool(date and date > marker), "project_id": project_id})

    jobs = db.scalars(select(Job).where(Job.project_id.in_(projects),
        Job.status.in_(("complete", "failed", "partial", "cancelled", "uncertain"))).order_by(Job.updated_at.desc()).limit(12))
    for job in jobs:
        label = "Website audit" if job.kind == "crawl" else "Scheduled monitoring" if job.kind == "monitoring" else "AI analysis"
        add("job:" + job.id, f"{label} {job.status}", "Review the latest result and observations.",
            job.updated_at, "/dashboard/website-audit" if job.kind == "crawl" else "/dashboard/monitoring", job.project_id)
    for model, heading, target in [(Report, "Report ready", "/dashboard/reports"), (Recommendation, "New recommendation", "/dashboard/recommendations")]:
        rows = db.scalars(select(model).where(model.project_id.in_(projects)).order_by(model.created_at.desc()).limit(5))
        for row in rows:
            label = row.title if model is Report else str(row.data.get("title", "Review your recommendations"))
            add(model.__tablename__ + ":" + row.id, heading, label[:160], row.created_at, target, row.project_id)
    if membership.role == "admin":
        paid = db.scalars(select(Invoice).where(Invoice.org_id == org.id, Invoice.status == "paid")
                          .order_by(Invoice.paid_at.desc()).limit(3))
        for invoice in paid:
            title = "Wallet top-up confirmed" if invoice.credit_amount is not None else "Subscription payment confirmed"
            add("invoice:" + invoice.id, title, invoice.number, invoice.paid_at, "/dashboard/credits")
        current = active_subscription(db, org.id)
        if current and now() < current.ends_at <= now() + timedelta(days=7):
            add("expiry:" + current.id, "Subscription term ends soon", f"Current term ends {current.ends_at.date()}.",
                current.ends_at - timedelta(days=7), "/dashboard/credits")
        if wallet(db, org.id)["low_balance"]:
            last = db.scalar(select(func.max(CreditEvent.created_at)).where(CreditEvent.org_id == org.id))
            if last:
                add("low:" + org.id, "Low credit balance", "Review your workspace wallet balance.", last, "/dashboard/credits")
        for invitation in db.scalars(select(Invitation).where(Invitation.org_id == org.id, Invitation.expires_at > now())
                                     .order_by(Invitation.created_at.desc()).limit(3)):
            add("invite:" + invitation.id, "Team invitation pending", "Review workspace team access.", invitation.created_at, "/dashboard/team")
    items = sorted(entries, key=lambda entry: entry["date"] or "", reverse=True)[:25]
    return {"items": items, "unread": sum(item["unread"] for item in items)}


@router.post("/workspaces/{org_id}/notifications/read")
def mark_notifications(org_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id)
    lock_budgets(db)
    key = f"seen:{user.id}:{org_id}"
    row = db.get(ApplicationSetting, key) or ApplicationSetting(key=key)
    row.value = {"through": timestamp(now())}
    db.add(row)
    return {"ok": True}


@router.post("/billing/workspaces/{org_id}/top-ups", status_code=201)
def request_topup(org_id: str, body: WalletPurchase, user=Depends(current_user), db: Session = Depends(database)):
    org, _ = org_access(db, user, org_id, {"admin"})
    lock_budgets(db)
    return invoice_data(request_wallet_invoice(db, org, user.id, body, payment_currencies(db)))


@router.post("/billing/workspaces/{org_id}/top-ups/{invoice_id}/withdraw")
def withdraw_topup(org_id: str, invoice_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id, {"admin"})
    lock_budgets(db)
    row = require(db.scalar(select(Invoice).where(Invoice.org_id == org_id, Invoice.id == invoice_id,
                                                 Invoice.credit_amount.is_not(None))))
    withdraw_invoice(db, row)
    audit(db, "billing.invoice_withdrawn", user.id, org_id, invoice_id)
    return invoice_data(row)


@router.post("/billing/workspaces/{org_id}/subscriptions/{subscription_id}/cancel")
def cancel_subscription(org_id: str, subscription_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id, {"admin"})
    lock_budgets(db)
    row = require(db.scalar(select(Subscription).where(Subscription.org_id == org_id, Subscription.id == subscription_id)))
    cancel_request(db, row)
    audit(db, "billing.cancellation_requested", user.id, org_id, subscription_id)
    return subscription_data(db, row)


@router.get("/billing/workspaces/{org_id}/invoices/{invoice_id}/pdf")
def invoice_pdf(org_id: str, invoice_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org, _ = org_access(db, user, org_id, {"admin"})
    row = require(db.scalar(select(Invoice).where(Invoice.org_id == org_id, Invoice.id == invoice_id)))
    output = BytesIO()
    document = canvas.Canvas(output, pagesize=(612, 792))
    document.setTitle(row.number)
    document.setFillColorRGB(0.06, 0.1, 0.17)
    document.setFont("Helvetica-Bold", 23)
    document.drawString(44, 730, "Signalbase invoice")
    document.setFont("Helvetica", 12)
    amount = Decimal(row.amount_minor) / (10 ** digits(row.currency))
    for index, line in enumerate([row.number, f"Issued to {org.name[:72]}", row.description,
                                  f"Amount: {row.currency} {amount:.{digits(row.currency)}f}",
                                  f"Status: {row.status.replace('_', ' ').title()}", f"Issued: {row.created_at.date()}"]):
        document.drawString(44, 680 - index * 27, line)
    document.save()
    return HTTPResponse(output.getvalue(), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{row.number}.pdf"'})


@router.get("/admin/billing/workspace-list")
def billing_workspaces(q: str = "", user=Depends(admin_user), db: Session = Depends(database)):
    search = q.strip()[:160].lower()
    admin_email = select(User.email).join(Membership, Membership.user_id == User.id).where(
        Membership.org_id == Organization.id, Membership.role == "admin"
    ).order_by(Membership.created_at, Membership.id).limit(1).correlate(Organization).scalar_subquery()
    query = select(Organization, admin_email)
    if search:
        matches_member = select(Membership.org_id).join(User, Membership.user_id == User.id).where(
            func.lower(User.email).contains(search, autoescape=True))
        query = query.where(func.lower(Organization.name).contains(search, autoescape=True) |
                            Organization.id.in_(matches_member) | (Organization.id == search))
    return [{**serialize(row, "id", "name", "suspended"), "admin_email": email}
            for row, email in db.execute(query.order_by(Organization.name, Organization.id).limit(100))]


@router.get("/admin/billing/workspaces/{org_id}/wallet")
def managed_wallet(org_id: str, user=Depends(admin_user), db: Session = Depends(database)):
    require(db.get(Organization, org_id))
    rows = db.scalars(select(CreditEvent).where(CreditEvent.org_id == org_id)
                      .order_by(CreditEvent.created_at.desc(), CreditEvent.id).limit(20))
    return {"wallet": wallet(db, org_id), "activity": [serialize(row, "id", "kind", "amount", "description", "created_at") for row in rows]}


@router.get("/admin/billing/invoices")
def billing_invoices(user=Depends(admin_user), db: Session = Depends(database)):
    rows = db.execute(select(Invoice, Organization).join(Organization, Invoice.org_id == Organization.id)
                      .order_by(Invoice.created_at.desc()).limit(100))
    return [{**invoice_data(row), "workspace": org.name, "org_id": org.id} for row, org in rows]


@router.get("/admin/billing/subscriptions")
def billing_subscriptions(user=Depends(admin_user), db: Session = Depends(database)):
    rows = db.execute(select(Subscription, Organization).join(Organization, Subscription.org_id == Organization.id)
                      .order_by(Subscription.created_at.desc()).limit(100))
    return [{**subscription_data(db, row), "workspace": org.name, "org_id": org.id} for row, org in rows]


@router.post("/admin/billing/subscriptions/{subscription_id}/policy")
def update_subscription(subscription_id: str, body: SubscriptionPolicy, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    row = require(db.get(Subscription, subscription_id))
    if body.action == "cancel":
        cancel_request(db, row)
    elif body.action == "suspend" and row.status in {"active", "scheduled"}:
        row.status = "suspended"
    elif body.action == "resume" and row.status == "suspended" and row.ends_at and row.ends_at > now():
        row.status = "scheduled" if row.starts_at > now() else "active"
        sync_due(db, row.org_id)
    else:
        raise HTTPException(409, "This action is unavailable for the current subscription status.")
    audit(db, "billing.subscription_policy", user.id, row.org_id, row.id, action_type=body.action)
    return subscription_data(db, row)


@router.post("/admin/billing/invoices/{invoice_id}/confirm")
def confirm_invoice(invoice_id: str, body: SettlementInput, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    invoice = require(db.get(Invoice, invoice_id))
    result = settle_manual(db, invoice, body, user.id)
    return serialize(result, "id", "amount_minor", "currency", "method", "recorded_at")


@router.post("/admin/billing/credits", status_code=201)
def add_credits(body: CreditTopUp, user=Depends(admin_user), db: Session = Depends(database)):
    if not body.amount or (body.amount < 0 and body.days is not None):
        raise HTTPException(422, "Enter a nonzero adjustment. Expiry applies only when adding credits.")
    lock_budgets(db)
    org = require(db.get(Organization, body.org_id))
    key = f"topup:{org.id}:{body.reference}"
    existing = db.scalar(select(CreditEvent).where(CreditEvent.event_key == key))
    if existing:
        if existing.amount != body.amount:
            raise HTTPException(409, "That reference already has a different credit adjustment.")
        return wallet(db, org.id)
    sync_due(db, org.id)
    if body.amount > 0:
        expiry = now() + timedelta(days=body.days) if body.days is not None else None
        grant(db, org.id, body.amount, expiry, key, kind="top_up")
    else:
        remove_available(db, org.id, -body.amount)
        add_event(db, org.id, key, "adjustment", body.amount, "Credits removed by an administrator")
    audit(db, "billing.credit_adjustment", user.id, org.id, reference=body.reference, amount=body.amount)
    db.flush()
    return wallet(db, org.id)


@router.put("/admin/billing/wallet-rate")
def set_wallet_rate(body: WalletRate, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    row = db.get(ApplicationSetting, "wallet_rate") or ApplicationSetting(key="wallet_rate")
    row.value = body.model_dump()
    db.add(row)
    audit(db, "billing.wallet_rate_changed", user.id, credits_per_usd=body.credits_per_usd)
    db.flush()
    return wallet_offer(db)


@router.get("/admin/billing/exchange-rates")
def exchange_rates(user=Depends(admin_user), db: Session = Depends(database)):
    return {"provider": get_settings().exchange_rate_provider, "rates": {code: rate_for(db, code) for code in CURRENCIES}}


@router.post("/admin/billing/exchange-rates/refresh")
def sync_rates(user=Depends(admin_user)):
    rate_limit(f"exchange-rates:{user.id}", 6, 3600)
    return {"updated": refresh_rates(lock_budgets, force=True)}


@router.put("/admin/billing/exchange-rates/{currency}")
def set_rate(currency: Currency, body: CurrencyOverride, user=Depends(admin_user), db: Session = Depends(database)):
    if currency == "USD":
        raise HTTPException(422, "USD is the base currency.")
    lock_budgets(db)
    row = db.scalar(select(ExchangeRate).where(ExchangeRate.currency == currency, ExchangeRate.source == "manual"))
    if body.rate is None:
        if row:
            db.delete(row)
    else:
        row = row or ExchangeRate(currency=currency, source="manual")
        row.rate, row.observed_at, row.fetched_at = format(body.rate, "f"), now(), now()
        db.add(row)
    db.flush()
    audit(db, "billing.exchange_rate_changed", user.id, target=currency, manual=body.rate is not None)
    return rate_for(db, currency)


@router.get("/admin/billing/credits/config")
def credit_policy(user=Depends(admin_user), db: Session = Depends(database)):
    return {"values": weights(db)}


@router.put("/admin/billing/credits/config")
def set_credit_policy(body: Weights, user=Depends(admin_user), db: Session = Depends(database)):
    import re
    if any(not re.fullmatch(r"[A-Za-z0-9_.:-]{1,120}", key) for key in body.values):
        raise HTTPException(422, "Credit weight keys may contain letters, numbers, dots, colons and hyphens.")
    lock_budgets(db)
    row = db.get(ApplicationSetting, "credit_weights") or ApplicationSetting(key="credit_weights")
    row.value = body.values
    db.add(row)
    audit(db, "billing.credit_policy_changed", user.id)
    return {"values": weights(db)}


@router.get("/admin/billing/payment-policy")
def get_policy(user=Depends(admin_user), db: Session = Depends(database)):
    return policy(db)


@router.put("/admin/billing/payment-policy")
def set_policy(body: CheckoutPolicy, user=Depends(admin_user), db: Session = Depends(database)):
    if body.armed and (not get_settings().payments_enabled or not configured_merchant()):
        raise HTTPException(409, "Configure the merchant and enable the backend environment switch before arming checkout.")
    lock_budgets(db)
    row = db.get(ApplicationSetting, "checkout_policy") or ApplicationSetting(key="checkout_policy")
    row.value = {"armed": body.armed}
    db.add(row)
    audit(db, "billing.checkout_policy_changed", user.id, armed=body.armed)
    db.flush()
    return policy(db)


@router.get("/admin/billing/financials")
def financials(user=Depends(admin_user), db: Session = Depends(database)):
    stamp = now()
    month = stamp.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    sum_of = lambda column, *conditions: db.scalar(select(func.coalesce(func.sum(column), 0)).where(*conditions))
    invoiced = sum_of(Invoice.usd_minor, Invoice.created_at >= month, Invoice.status != "void")
    collected = sum_of(Settlement.usd_minor, Settlement.recorded_at >= month)
    supplier = sum_of(Usage.actual, Usage.request_at >= month)
    estimated = sum_of(Usage.ceiling, Usage.request_at >= month, Usage.actual.is_(None))
    open_count = db.scalar(select(func.count()).select_from(Invoice).where(Invoice.status == "open"))
    credits = sum_of(CreditEvent.amount, CreditEvent.created_at >= month, CreditEvent.kind == "spent")
    purchases = sum_of(CreditEvent.amount, CreditEvent.created_at >= month, CreditEvent.kind == "purchase")
    receipt_rows = db.scalars(select(Settlement).where(Settlement.recorded_at >= month)
                             .order_by(Settlement.recorded_at.desc()).limit(100))
    return {"credits_purchased": purchases, "invoiced_usd_minor": invoiced, "collected_usd_minor": collected,
            "supplier_actual_micro": supplier, "supplier_estimated_micro": estimated,
            "contribution_after_known_costs_usd_minor": collected - round_minor(Decimal(supplier) / 10000),
            "open_invoices": open_count, "credits_used": -credits,
            "settlements": [serialize(row, "id", "invoice_id", "method", "reference", "currency", "amount_minor", "recorded_at")
                            for row in receipt_rows]}
