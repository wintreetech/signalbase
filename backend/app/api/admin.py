from datetime import timedelta
from typing import Literal

import redis
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.api.auth import user_data
from app.api.projects import org_data, project_data
from app.core.config import get_settings
from app.core.database import database, now
from app.core.security import admin_user, audit, current_user, org_access, project_access, rate_limit
from app.integrations.dataforseo import ProviderError
from app.integrations.registry import PROVIDERS
from app.models import ApplicationSetting, Audit, Contact, Job, Organization, Project, Report, Schedule, Usage, User, UserSession
from app.schemas import BudgetInput, GlobalSettings, OrgAdminUpdate, Platform, Reconciliation, Suspension
from app.services.billing import check_provider, flags, lock_budgets, period_total
from app.services.credits import close_usage
from app.services.work import job_data
from app.utils.records import dollars, micro, require, serialize

router = APIRouter(tags=["Administration"])
ACTIVITY = ("id", "job_id", "project_id", "org_id", "provider", "endpoint", "status", "task_id",
            "input_tokens", "output_tokens", "request_at", "error", "created_at")


def usage_data(row):
    return {**serialize(row, *ACTIVITY), "estimated_usd": dollars(row.ceiling), "actual_usd": dollars(row.actual)}


def usage_totals(db, *filters):
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    month = today.replace(day=1)
    grouped = db.execute(select(Usage.provider, func.count()).where(Usage.created_at >= month, *filters)
                         .group_by(Usage.provider))
    providers = [{"provider": provider, "requests": count,
                  "month_usd": dollars(period_total(db, month, *filters, Usage.provider == provider))}
                 for provider, count in grouped]
    return {"daily_usd": dollars(period_total(db, today, *filters)), "monthly_usd": dollars(period_total(db, month, *filters)),
            "requests": db.scalar(select(func.count()).select_from(Usage).where(Usage.request_at.is_not(None), *filters)),
            "failed": db.scalar(select(func.count()).select_from(Usage).where(Usage.status.in_(("failed", "uncertain")), *filters)),
            "providers": providers}


@router.get("/usage/{org_id}")
def workspace_usage(org_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org, _ = org_access(db, user, org_id, {"admin"})
    if get_settings().enforce_customer_credits and not user.super_admin:
        raise HTTPException(403, "Supplier expense records require platform administration.")
    filters = (Usage.org_id == org.id,)
    rows = db.scalars(select(Usage).where(*filters).order_by(Usage.created_at.desc()).limit(100))
    day = func.date(Usage.request_at)
    daily = db.execute(select(day, func.count(), func.sum(func.coalesce(Usage.actual, Usage.ceiling)))
                       .where(*filters, Usage.request_at >= now() - timedelta(days=30))
                       .group_by(day).order_by(day))
    return {**usage_totals(db, *filters), "limit_usd": dollars(org.monthly_limit),
            "execution_limit": org.monthly_execution_limit, "items": [usage_data(row) for row in rows],
            "trend": [{"date": str(day), "requests": count, "counted_usd": dollars(cost)} for day, count, cost in daily]}


@router.patch("/settings/projects/{project_id}/budget")
def project_budget(project_id: str, body: BudgetInput, user=Depends(current_user), db: Session = Depends(database)):
    row, org, _ = project_access(db, user, project_id, admin=True)
    lock_budgets(db)
    row.monthly_limit = micro(body.monthly_limit_usd) if body.monthly_limit_usd is not None else None
    audit(db, "project.budget_changed", user.id, org.id, row.id, monthly_limit_usd=body.monthly_limit_usd)
    return {"monthly_limit_usd": dollars(row.monthly_limit)}


@router.get("/admin/overview")
def overview(user=Depends(admin_user), db: Session = Depends(database)):
    def count(model, *filters):
        return db.scalar(select(func.count()).select_from(model).where(*filters))
    return {"users": count(User), "organizations": count(Organization), "projects": count(Project),
            "schedules": count(Schedule, Schedule.enabled.is_(True)), "queued_jobs": count(Job, Job.status == "queued"),
            "active_jobs": count(Job, Job.status.in_(("running", "waiting"))), **usage_totals(db)}


@router.get("/admin/settings")
@router.get("/settings")
def get_config(user=Depends(admin_user), db: Session = Depends(database)):
    settings = get_settings()
    return {"effective": flags(db), "configured": {"dataforseo": bool(settings.dataforseo_login and settings.dataforseo_password),
            "openai": bool(settings.openai_api_key and settings.openai_model), "smtp": bool(settings.smtp_host)},
            "queue_mode": settings.queue_mode}


@router.post("/admin/integrations/dataforseo/models/{platform}")
def provider_models(platform: Platform, user=Depends(admin_user), db: Session = Depends(database)):
    rate_limit(f"provider-metadata:{user.id}", 8)
    check_provider(db, "dataforseo", require_enabled=False)
    try:
        rows = PROVIDERS["dataforseo"].models(platform)
    except ProviderError as error:
        raise HTTPException(502, str(error)) from None
    audit(db, "platform.provider_checked", user.id, target=platform, provider="dataforseo")
    return {"platform": platform, "models": rows}


@router.put("/admin/settings")
def set_config(body: GlobalSettings, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    row = db.get(ApplicationSetting, "limits") or ApplicationSetting(key="limits")
    row.value = body.model_dump()
    db.add(row)
    db.flush()
    audit(db, "platform.settings_changed", user.id, **row.value)
    return {"effective": flags(db)}


@router.get("/admin/health")
def health(user=Depends(admin_user), db: Session = Depends(database)):
    db.execute(text("SELECT 1"))
    settings = get_settings()
    broker = "unused"
    if settings.queue_mode == "celery":
        try:
            with redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2) as client:
                broker = "ready" if client.ping() else "unavailable"
        except redis.RedisError:
            broker = "unavailable"
    running = db.scalar(select(func.count()).select_from(Job).where(Job.lease_until > now(), Job.status == "running"))
    return {"database": "ready", "redis": broker, "running_leases": running}


@router.get("/admin/{section}")
def list_admin(section: Literal["users", "organizations", "projects", "jobs", "reports", "audit-logs", "api-usage", "contact"],
               search: str = "", offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100),
               user=Depends(admin_user), db: Session = Depends(database)):
    model, formatter = {
        "users": (User, lambda row: {**user_data(row), "suspended": row.suspended,
                                    "monthly_execution_limit": row.monthly_execution_limit}),
        "organizations": (Organization, org_data),
        "projects": (Project, lambda row: project_data(db, row)),
        "jobs": (Job, job_data),
        "reports": (Report, lambda row: serialize(row, "id", "project_id", "title", "created_at")),
        "audit-logs": (Audit, lambda row: serialize(row, "id", "created_at", "action", "actor_id", "org_id", "target", "details")),
        "api-usage": (Usage, usage_data),
        "contact": (Contact, lambda row: serialize(row, "id", "email", "name", "message", "created_at")),
    }[section]
    statement = select(model)
    if search:
        columns = {"users": User.email, "organizations": Organization.name, "projects": Project.name, "jobs": Job.status,
                   "reports": Report.title, "audit-logs": Audit.action, "api-usage": Usage.provider, "contact": Contact.email}
        statement = statement.where(columns[section].icontains(search[:200], autoescape=True))
    rows = list(db.scalars(statement.order_by(model.created_at.desc(), model.id).offset(offset).limit(limit + 1)))
    data = {"items": [formatter(row) for row in rows[:limit]], "next_offset": offset + limit if len(rows) > limit else None}
    if section == "api-usage":
        data["totals"] = usage_totals(db)
    return data


@router.patch("/admin/users/{user_id}")
def suspend_user(user_id: str, body: Suspension, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    target = require(db.get(User, user_id))
    if target.super_admin and body.suspended:
        raise HTTPException(422, "Super administrators are managed through the secure operator CLI.")
    target.suspended = body.suspended
    if "monthly_execution_limit" in body.model_fields_set:
        target.monthly_execution_limit = body.monthly_execution_limit
    if body.suspended:
        db.execute(delete(UserSession).where(UserSession.user_id == target.id))
    audit(db, "platform.account_policy_changed", user.id, target=target.id, suspended=body.suspended,
          monthly_execution_limit=target.monthly_execution_limit)
    return {**user_data(target), "suspended": target.suspended, "monthly_execution_limit": target.monthly_execution_limit}


@router.patch("/admin/api-usage/{usage_id}/reconcile")
def reconcile(usage_id: str, body: Reconciliation, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    row = require(db.get(Usage, usage_id))
    if row.status not in {"uncertain", "complete", "failed"} or row.actual is not None:
        raise HTTPException(409, "This expense is already reconciled or remains active.")
    if row.status == "uncertain":
        row.status = "failed"
    row.actual = micro(body.actual_usd)
    close_usage(db, row)
    audit(db, "platform.usage_reconciled", user.id, row.org_id, row.id, amount_usd=body.actual_usd, evidence=body.evidence)
    return usage_data(row)


@router.patch("/admin/organizations/{org_id}")
def manage_org(org_id: str, body: OrgAdminUpdate, user=Depends(admin_user), db: Session = Depends(database)):
    lock_budgets(db)
    row = require(db.get(Organization, org_id))
    for field in ("tier", "suspended", "project_limit", "monthly_execution_limit", "platform_access"):
        setattr(row, field, getattr(body, field))
    row.monthly_limit = micro(body.monthly_limit_usd) if body.monthly_limit_usd is not None else None
    audit(db, "platform.organization_policy_changed", user.id, row.id, row.id, **body.model_dump())
    return org_data(row)
