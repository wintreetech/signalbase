from datetime import datetime, time
from decimal import Decimal
from secrets import token_hex

from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import now
from app.core.security import audit
from app.models import Organization
from app.models.commerce import Checkout, CreditLot, Invoice, PlanVersion, Settlement, Subscription
from app.services.credits import active_subscription, add_months, grant, sync_subscription
from app.services.pricing import currency_set, wallet_offer
from app.utils.records import serialize


def invoices_for(db, org_id):
    items = db.scalars(select(Invoice).where(Invoice.org_id == org_id).order_by(Invoice.created_at.desc()).limit(50))
    return [invoice_data(row) for row in items]


def invoice_data(row):
    return serialize(row, "id", "number", "status", "currency", "amount_minor", "description",
                     "created_at", "paid_at", "rate_snapshot", "credit_amount")


def subscription_data(db, row):
    if not row:
        return None
    version = db.get(PlanVersion, row.plan_version_id)
    state = row.status
    if state in {"active", "trial", "scheduled"} and row.ends_at and row.ends_at <= now():
        state = "cancelled" if row.cancel_at_end else "expired"
    return {**serialize(row, "id", "cycle", "starts_at", "ends_at", "cancel_at_end", "created_at"),
            "status": state, "plan": version.name, "version": version.version, "credits": version.credits,
            "price": row.price_snapshot}


def request_wallet_invoice(db, org, user_id, body, settlement_currencies):
    if org.suspended:
        raise HTTPException(403, "This workspace is suspended.")
    request_id = str(body.request_id)
    amount = body.amount_usd * 100
    existing = db.scalar(select(Invoice).where(Invoice.topup_request_id == request_id))
    if existing:
        if existing.org_id != org.id or existing.amount_minor != amount or existing.credit_amount != body.expected_credits:
            raise HTTPException(409, "This purchase request has already been used.")
        return existing
    if "USD" not in settlement_currencies:
        raise HTTPException(409, "USD wallet funding is unavailable. Contact billing.")
    credits = body.amount_usd * wallet_offer(db)["credits_per_usd"]
    if credits != body.expected_credits:
        raise HTTPException(409, "The credit rate changed. Review the updated quote before requesting an invoice.")
    pending = db.scalar(select(Invoice.id).where(Invoice.org_id == org.id, Invoice.credit_amount.is_not(None),
                                                Invoice.status == "open").limit(1))
    if pending:
        raise HTTPException(409, "Confirm or withdraw the open wallet invoice before requesting another.")
    invoice = Invoice(org_id=org.id, credit_amount=credits, topup_request_id=request_id,
                      number=f"SB-{now().year}-{token_hex(6).upper()}", status="open", currency="USD",
                      amount_minor=amount, usd_minor=amount, rate_snapshot={}, description=f"Wallet top-up · {credits:,} credits")
    db.add(invoice)
    db.flush()
    audit(db, "billing.invoice_created", user_id, org.id, invoice.id, number=invoice.number)
    return invoice


def withdraw_invoice(db, invoice):
    attempt = db.scalar(select(Checkout.id).where(Checkout.invoice_id == invoice.id, Checkout.status == "pending").limit(1))
    if invoice.status != "open" or attempt:
        raise HTTPException(409, "Only an open invoice without an active checkout can be withdrawn.")
    invoice.status = "void"


def cancel_request(db, subscription):
    if subscription.status == "pending_activation":
        invoice = db.scalar(select(Invoice).where(Invoice.subscription_id == subscription.id))
        withdraw_invoice(db, invoice)
        subscription.status = "cancelled"
    elif subscription.status in {"active", "trial", "scheduled"}:
        subscription.cancel_at_end = True
    else:
        raise HTTPException(409, "This subscription cannot be cancelled.")


def record_settlement(db, invoice, *, amount_minor, currency, method, reference, received_at, actor=None):
    versioned_ref = f"{method}:{reference}"
    existing = db.scalar(select(Settlement).where(Settlement.invoice_id == invoice.id))
    if existing:
        if existing.reference != versioned_ref or existing.currency != currency or existing.amount_minor != amount_minor:
            raise HTTPException(409, "This invoice already has a confirmed settlement.")
        return existing
    if invoice.status != "open" or amount_minor != invoice.amount_minor or currency != invoice.currency:
        raise HTTPException(409, "The confirmed currency and amount must match the open invoice exactly.")
    if db.scalar(select(Settlement.id).where(Settlement.reference == versioned_ref)):
        raise HTTPException(409, "That settlement reference is already recorded.")
    org = db.get(Organization, invoice.org_id)
    if not org or org.suspended:
        raise HTTPException(409, "Restore access to this workspace before confirming its payment.")
    if invoice.credit_amount is not None:
        grant(db, org.id, invoice.credit_amount, None, f"invoice:{invoice.id}", kind="purchase",
              description=f"Wallet payment confirmed · {invoice.number}")
    else:
        activate_legacy_subscription(db, invoice)
    invoice.status, invoice.paid_at = "paid", received_at
    row = Settlement(invoice_id=invoice.id, reference=versioned_ref, method=method, amount_minor=amount_minor, currency=currency,
                     usd_minor=invoice.usd_minor, recorded_by=actor, recorded_at=received_at)
    db.add(row)
    audit(db, "billing.payment_confirmed", actor, org.id, invoice.id, method=method, number=invoice.number)
    db.flush()
    return row


def activate_legacy_subscription(db, invoice):
    subscription = db.get(Subscription, invoice.subscription_id)
    if subscription.status != "pending_activation":
        raise HTTPException(409, "Only a pending subscription can be activated.")
    prior = active_subscription(db, invoice.org_id)
    stamp = now()
    renewed = prior and subscription.price_snapshot.get("renewal_of") == prior.id
    starts = prior.ends_at if renewed else stamp
    if prior and not renewed:
        prior.status, prior.ends_at, prior.next_credit_at = "cancelled", stamp, None
        for lot in db.scalars(select(CreditLot).where(CreditLot.subscription_id == prior.id, CreditLot.expires_at > stamp)):
            lot.expires_at = stamp
    subscription.starts_at = starts
    subscription.ends_at = add_months(starts, 12 if subscription.cycle == "annual" else 1)
    subscription.next_credit_at = starts
    subscription.status = "scheduled" if starts > stamp else "active"
    sync_subscription(db, subscription)


def settle_manual(db, invoice, body, actor):
    if body.received_on > now().date() or body.amount_minor <= 0:
        raise HTTPException(422, "Enter a positive amount and the date the payment was received.")
    if body.currency not in currency_set(get_settings().manual_payment_currencies):
        raise HTTPException(422, "The configured manual settlement methods do not support this currency.")
    attempt = db.scalar(select(Checkout.id).where(Checkout.invoice_id == invoice.id, Checkout.status == "pending").limit(1))
    if attempt:
        raise HTTPException(409, "Reconcile the outstanding automatic checkout before recording a manual settlement.")
    return record_settlement(db, invoice, amount_minor=body.amount_minor, currency=body.currency, method="manual",
                             reference=body.reference, received_at=datetime.combine(body.received_on, time.min), actor=actor)
