import calendar
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select

from app.core.database import now, transaction
from app.core.security import project_access
from app.models import Estimate, Job, Schedule, User
from app.services.billing import PRICING_VERSION, flags, lock_budgets, reserve
from app.services.credits import require_monitoring


def next_run(stamp, zone_name, frequency, hour, every_days):
    local = stamp.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone_name))
    target = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if frequency == "monthly":
        year, month = (target.year + 1, 1) if target.month == 12 else (target.year, target.month + 1)
        target = target.replace(year=year, month=month, day=min(target.day, calendar.monthrange(year, month)[1]))
    else:
        target += timedelta(days={"daily": 1, "weekly": 7, "custom": every_days}[frequency])
    return target.astimezone(timezone.utc).replace(tzinfo=None)


def schedule_due():
    with transaction() as db:
        if not flags(db)["scheduled_enabled"]:
            return
        ids = list(db.scalars(select(Schedule.id).where(Schedule.enabled.is_(True), Schedule.next_at <= now()).limit(30)))
    for schedule_id in ids:
        with transaction() as db:
            lock_budgets(db)
            row = db.get(Schedule, schedule_id)
            if not row or not row.enabled or row.next_at > now() or not flags(db)["scheduled_enabled"]:
                continue
            row.next_at = next_run(now(), row.time_zone, row.frequency, row.local_hour, row.every_days)
            user = db.get(User, row.user_id)
            try:
                if not user or user.suspended:
                    raise HTTPException(403, "The approving administrator is unavailable.")
                project, org, _ = project_access(db, user, row.project_id, write=True, admin=True)
                require_monitoring(db, org.id)
                if db.scalar(select(Job.id).where(Job.project_id == project.id, Job.kind == "monitoring",
                             Job.status.in_(("queued", "waiting", "running"))).limit(1)):
                    row.last_error = "The previous run is still active."
                    continue
                with db.begin_nested():
                    estimate = Estimate(project_id=project.id, user_id=user.id, kind="analysis",
                        lines=row.approved_lines, ceiling=row.ceiling, pricing_version=PRICING_VERSION, expires_at=now())
                    db.add(estimate)
                    db.flush()
                    reserve(db, project, org, user.id, estimate, kind="monitoring", already_locked=True)
                row.last_error = None
            except HTTPException as error:
                row.last_error = error.detail
                row.enabled = False
