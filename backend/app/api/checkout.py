import json
from datetime import timedelta
from secrets import token_hex
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import database, now, transaction
from app.core.security import admin_user, audit, client_ip, current_user, org_access, rate_limit
from app.integrations.checkout import PAYMENT_ID, REF, cents, checkout_form, inquiry, require_merchant, verify_callback
from app.models.commerce import Checkout, CreditLot, Invoice, Subscription
from app.services.billing import lock_budgets
from app.services.subscriptions import record_settlement
from app.utils.records import require

router = APIRouter(tags=["Hosted payments"])


@router.post("/billing/workspaces/{org_id}/invoices/{invoice_id}/checkout")
def start_checkout(org_id: str, invoice_id: str, request: Request, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id, {"admin"})
    merchant = require_merchant(db)
    rate_limit(f"checkout:{user.id}", 10)
    lock_budgets(db)
    merchant = require_merchant(db)
    invoice = require(db.scalar(select(Invoice).where(Invoice.org_id == org_id, Invoice.id == invoice_id)))
    if invoice.status != "open" or invoice.currency not in merchant.currencies:
        raise HTTPException(409, "This invoice is unavailable for automatic payment.")
    attempt = db.scalar(select(Checkout).where(Checkout.invoice_id == invoice.id, Checkout.status == "pending")
                        .order_by(Checkout.created_at.desc()).limit(1))
    if attempt:
        raise HTTPException(409, "This invoice has an unresolved checkout attempt. Contact billing for verification.")
    if not attempt:
        attempt = Checkout(invoice_id=invoice.id, reference=token_hex(32), status="pending", expires_at=now() + timedelta(minutes=30))
        db.add(attempt)
        db.flush()
    audit(db, "billing.checkout_opened", user.id, org_id, invoice.id)
    return checkout_form(merchant, invoice, attempt, client_ip(request))


async def callback_fields(request: Request):
    raw = await request.body()
    if not raw or len(raw) > 16384:
        raise HTTPException(422, "The payment response payload is invalid.")
    try:
        if request.headers.get("content-type", "").split(";", 1)[0] == "application/json":
            fields = json.loads(raw)
            if type(fields.get("paymentId")) is int:
                fields["paymentId"] = str(fields["paymentId"])
            return fields
        values = parse_qs(raw.decode("utf-8"), keep_blank_values=True, max_num_fields=80)
        if any(len(values.get(key, [])) > 1 for key in ("paymentId", "amount", "checksum", "merchantTransactionId", "status", "transactionStatus")):
            raise ValueError
        return {key: items[0] for key, items in values.items()}
    except (AttributeError, TypeError, ValueError, UnicodeError):
        raise HTTPException(422, "The payment response fields are invalid.") from None


def link_callback(reference, fields, hosted):
    with transaction() as db:
        require_merchant(db)
        lock_budgets(db)
        merchant = require_merchant(db)
        identifier, amount = verify_callback(merchant, fields, reference, hosted=hosted)
        attempt = require(db.scalar(select(Checkout).where(Checkout.reference == reference)))
        invoice = require(db.get(Invoice, attempt.invoice_id))
        if amount != invoice.amount_minor or (hosted and str(fields.get("currency", "")).upper() != invoice.currency):
            raise HTTPException(409, "The payment does not match the invoice amount or currency.")
        if attempt.gateway_reference and attempt.gateway_reference != identifier:
            raise HTTPException(409, "This checkout already has a different payment reference.")
        attempt.gateway_reference = identifier
        return attempt.id


def verify_purchase(attempt_id):
    with transaction() as db:
        merchant = require_merchant(db)
        attempt = require(db.get(Checkout, attempt_id))
        identifier = attempt.gateway_reference
    if not identifier or not PAYMENT_ID.fullmatch(identifier):
        raise HTTPException(409, "The provider has not supplied a payment reference.")
    data = inquiry(merchant, identifier)
    with transaction() as db:
        lock_budgets(db)
        require_merchant(db)
        attempt = require(db.get(Checkout, attempt_id))
        invoice = require(db.get(Invoice, attempt.invoice_id))
        if str(data.get("paymentId")) != identifier or data.get("merchantTransactionId") != attempt.reference:
            raise HTTPException(409, "The verified payment reference does not match this invoice.")
        if str(data.get("currency")).upper() != invoice.currency or cents(data.get("amount")) != invoice.amount_minor:
            raise HTTPException(409, "The verified payment amount or currency does not match this invoice.")
        status = str(data.get("status", "")).lower()
        if any(value in status for value in ("refund", "chargeback", "dispute")) or any(
            data.get(field) and cents(data[field]) for field in ("refundamount", "chargebackamount")
        ):
            attempt.status = "review"
            invoice.status = "review" if invoice.status == "paid" else invoice.status
            if invoice.credit_amount is not None:
                lot = db.scalar(select(CreditLot).where(CreditLot.source_key == f"invoice:{invoice.id}"))
                if lot and (lot.expires_at is None or lot.expires_at > now()):
                    lot.expires_at = now()
            elif invoice.subscription_id:
                subscription = db.get(Subscription, invoice.subscription_id)
                if subscription and subscription.status in {"active", "scheduled"}:
                    subscription.status = "suspended"
                    for lot in db.scalars(select(CreditLot).where(CreditLot.subscription_id == subscription.id)):
                        lot.expires_at = now()
            audit(db, "billing.checkout_requires_review", org=invoice.org_id, target=invoice.id)
        elif status == "capturesuccess" and data.get("transactionStatus") == "Y" and attempt.status != "review":
            record_settlement(db, invoice, amount_minor=invoice.amount_minor, currency=invoice.currency,
                              method="hosted", reference=identifier, received_at=now())
            attempt.status = "paid"
        elif data.get("transactionStatus") == "N" and attempt.status == "pending":
            attempt.status = "failed"
        return {"status": attempt.status}


@router.post("/billing/gateway/notify/{reference}")
def notification(reference: str, fields=Depends(callback_fields)):
    if not REF.fullmatch(reference):
        raise HTTPException(404, "Checkout reference not found.")
    attempt_id = link_callback(reference, fields, False)
    verify_purchase(attempt_id)
    return {"received": True}


@router.post("/billing/gateway/return/{reference}")
def checkout_return(reference: str, fields=Depends(callback_fields)):
    if not REF.fullmatch(reference):
        raise HTTPException(404, "Checkout reference not found.")
    attempt_id = link_callback(reference, fields, True)
    verify_purchase(attempt_id)
    return RedirectResponse(f"{get_settings().frontend_url.rstrip('/')}/dashboard/credits", status_code=303)


@router.get("/billing/gateway/return/{reference}")
def checkout_landing(reference: str):
    if not REF.fullmatch(reference):
        raise HTTPException(404, "Checkout reference not found.")
    return RedirectResponse(f"{get_settings().frontend_url.rstrip('/')}/dashboard/credits", status_code=303)


@router.get("/admin/billing/checkouts")
def checkouts(user=Depends(admin_user), db: Session = Depends(database)):
    rows = db.execute(select(Checkout, Invoice).join(Invoice, Checkout.invoice_id == Invoice.id)
                      .order_by(Checkout.created_at.desc()).limit(80))
    return [{"id": row.id, "invoice": invoice.number, "status": row.status,
             "can_verify": bool(row.gateway_reference), "created_at": row.created_at} for row, invoice in rows]


@router.post("/admin/billing/checkouts/{attempt_id}/verify")
def reconcile(attempt_id: str, user=Depends(admin_user)):
    rate_limit(f"checkout-inquiry:{user.id}", 16)
    return verify_purchase(attempt_id)
