from calendar import monthrange

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import now
from app.models.commerce import CreditEvent, CreditHold, CreditLot, PlanVersion, Subscription


def add_months(stamp, count):
    index = stamp.month - 1 + count
    year, month = stamp.year + index // 12, index % 12 + 1
    return stamp.replace(year=year, month=month, day=min(stamp.day, monthrange(year, month)[1]))


def active_subscription(db, org_id):
    stamp = now()
    return db.scalar(select(Subscription).where(Subscription.org_id == org_id,
        Subscription.status.in_(("active", "trial", "scheduled")), Subscription.starts_at <= stamp,
        Subscription.ends_at > stamp).order_by(Subscription.starts_at.desc(), Subscription.created_at.desc()).limit(1))


def active_plan(db, org_id):
    subscription = active_subscription(db, org_id)
    return db.get(PlanVersion, subscription.plan_version_id) if subscription else None


def require_monitoring(db, org_id):
    if not get_settings().enforce_customer_credits:
        return
    plan = active_plan(db, org_id)
    if plan and not plan.policies.get("monitoring"):
        raise HTTPException(403, "Scheduled monitoring requires a plan that includes monitoring.")


def live_lots(db, org_id):
    usable_subscriptions = select(Subscription.id).where(Subscription.org_id == org_id,
        Subscription.status.in_(("active", "trial", "scheduled")), Subscription.starts_at <= now(), Subscription.ends_at > now())
    return select(CreditLot).where(CreditLot.org_id == org_id, CreditLot.remaining > 0,
                                  CreditLot.expires_at.is_(None) | (CreditLot.expires_at > now()),
                                  CreditLot.subscription_id.is_(None) | CreditLot.subscription_id.in_(usable_subscriptions))


def available(db, org_id):
    lots = live_lots(db, org_id).subquery()
    return db.scalar(select(func.coalesce(func.sum(lots.c.remaining), 0)))


def add_event(db, org_id, key, kind, amount, description, project_id=None, platform=None):
    db.add(CreditEvent(org_id=org_id, project_id=project_id, event_key=key, kind=kind, amount=amount,
                       description=description, platform=platform))


def grant(db, org_id, amount, expires_at, key, kind="allocation", subscription_id=None, description=None):
    existing = db.scalar(select(CreditLot).where(CreditLot.source_key == key))
    if existing is not None:
        return existing
    lot = CreditLot(org_id=org_id, remaining=amount, expires_at=expires_at, source_key=key, subscription_id=subscription_id)
    db.add(lot)
    add_event(db, org_id, key, kind, amount, description or ("Plan credits allocated" if kind == "allocation" else "Manual credit adjustment"))
    db.flush()
    return lot


def sync_subscription(db, row):
    stamp = now()
    if row.status not in {"active", "trial", "scheduled"}:
        return
    if row.ends_at <= stamp:
        row.status = "cancelled" if row.cancel_at_end else "expired"
        row.next_credit_at = None
        return
    if row.starts_at > stamp:
        return
    if row.status == "scheduled":
        row.status = "active"
    if not row.next_credit_at or row.next_credit_at > stamp:
        return
    version = db.get(PlanVersion, row.plan_version_id)
    allocation_date = row.next_credit_at
    period_index = (stamp.year - row.starts_at.year) * 12 + stamp.month - row.starts_at.month
    period_start = add_months(row.starts_at, period_index)
    if period_start > stamp:
        period_index -= 1
        period_start = add_months(row.starts_at, period_index)
    next_period = add_months(row.starts_at, period_index + 1)
    if version.rollover:
        first_index = (allocation_date.year - row.starts_at.year) * 12 + allocation_date.month - row.starts_at.month
        starts = [add_months(row.starts_at, index) for index in range(first_index, period_index + 1)]
    else:
        starts = [period_start]
    for start in starts:
        if version.credits:
            key = f"allocation:{row.id}:{start.date().isoformat()}"
            grant(db, row.org_id, version.credits, row.ends_at if version.rollover else min(row.ends_at, next_period),
                  key, subscription_id=row.id)
    row.next_credit_at = next_period if next_period < row.ends_at else None


def sync_due(db, org_id=None):
    stamp = now()
    query = select(Subscription).where(Subscription.status.in_(("active", "trial", "scheduled")),
                                      (Subscription.next_credit_at <= stamp) | (Subscription.ends_at <= stamp))
    if org_id:
        query = query.where(Subscription.org_id == org_id)
    for row in db.scalars(query.order_by(Subscription.starts_at).limit(500)):
        sync_subscription(db, row)
    expired = select(CreditLot).where(CreditLot.remaining > 0, CreditLot.expires_at <= stamp)
    if org_id:
        expired = expired.where(CreditLot.org_id == org_id)
    for lot in db.scalars(expired.limit(500)):
        add_event(db, lot.org_id, f"expiry:{lot.id}", "expired", -lot.remaining, "Unused credits expired")
        lot.remaining = 0


def require_balance(db, org_id, amount):
    if amount > available(db, org_id):
        raise HTTPException(409, "This workspace has insufficient credits. Add credits to the wallet before running analysis.")


def credit_lot_order():
    # Expiring credits are used first. Use the same order for reservations and corrections.
    return (CreditLot.expires_at.is_(None), CreditLot.expires_at, CreditLot.created_at, CreditLot.id)


def remove_available(db, org_id, amount):
    require_balance(db, org_id, amount)
    for lot in db.scalars(live_lots(db, org_id).order_by(*credit_lot_order())):
        taken = min(amount, lot.remaining)
        lot.remaining -= taken
        amount -= taken
        if not amount:
            break


def reserve_credits(db, job, rows, lines):
    if not get_settings().enforce_customer_credits or job.kind == "public_visibility" or not rows:
        return
    org_id = rows[0].org_id
    required = sum(line.get("credits", 0) for line in lines)
    require_balance(db, org_id, required)
    lots = list(db.scalars(live_lots(db, org_id).order_by(*credit_lot_order())))
    cursor = 0
    for usage in rows:
        line = lines[usage.line_number]
        remaining = line["credits"]
        while remaining:
            lot = lots[cursor]
            used = min(remaining, lot.remaining)
            lot.remaining -= used
            remaining -= used
            db.add(CreditHold(usage_id=usage.id, lot_id=lot.id, amount=used, state="reserved"))
            if not lot.remaining:
                cursor += 1
        add_event(db, org_id, f"reserve:{usage.id}", "reserved", -line["credits"], "Analysis credits reserved",
                  usage.project_id, line.get("platform"))


def close_usage(db, usage):
    if usage.status not in {"released", "complete", "failed"}:
        return
    if usage.status == "failed" and usage.actual is None:
        return
    holds = list(db.scalars(select(CreditHold).where(CreditHold.usage_id == usage.id, CreditHold.state == "reserved")))
    if not holds:
        return
    spent = usage.status == "complete" or (usage.status == "failed" and usage.actual is not None and usage.actual > 0)
    line = usage_line(db, usage)
    restore = 0
    for hold in holds:
        hold.state = "spent" if spent else "released"
        if not spent:
            lot = db.get(CreditLot, hold.lot_id)
            if lot.expires_at is None or lot.expires_at > now():
                lot.remaining += hold.amount
                restore += hold.amount
    total = sum(hold.amount for hold in holds)
    add_event(db, usage.org_id, f"settlement:{usage.id}", "spent" if spent else "released",
              -total if spent else restore, "Analysis credits used" if spent else "Unused reservation released",
              usage.project_id, line.get("platform"))


def usage_line(db, usage):
    from app.models import Job
    job = db.get(Job, usage.job_id)
    return job.request["lines"][usage.line_number] if job else {}


def wallet(db, org_id):
    pending = db.scalar(select(func.coalesce(func.sum(CreditHold.amount), 0)).join(CreditLot, CreditLot.id == CreditHold.lot_id)
                        .where(CreditLot.org_id == org_id, CreditHold.state == "reserved"))
    used = db.scalar(select(func.coalesce(func.sum(CreditEvent.amount), 0)).where(
        CreditEvent.org_id == org_id, CreditEvent.kind == "spent", CreditEvent.created_at >= now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)))
    plan = active_subscription(db, org_id)
    balance = available(db, org_id)
    return {"available": balance, "reserved": pending, "period_used": -used,
            "next_renewal": (plan.next_credit_at or plan.ends_at) if plan else None,
            "low_balance": balance <= 25}
