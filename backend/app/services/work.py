import logging
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, select, update

from app.analytics.audit import audit_pages
from app.core.config import get_settings
from app.core.database import now, transaction
from app.core.security import project_access
from app.crawlers.site import crawl
from app.crawlers.urls import UnsafeURL
from app.integrations.dataforseo import ProviderError, money
from app.integrations.registry import PROVIDERS
from app.models import Crawl, Job, Page, Prompt, PublicCheck, Usage, User
from app.models.commerce import CreditHold, CreditLot, Subscription
from app.services.billing import check_provider, ensure_budget, flags, lock_budgets
from app.services.credits import active_plan, close_usage, require_monitoring
from app.services.observations import discovery_data, recommendation, save_enrichment, save_response
from app.services.public_checker import stage_visibility
from app.utils.records import serialize

logger = logging.getLogger(__name__)
ACTIVE = ("queued", "waiting", "running")
FINAL = ("complete", "partial", "failed", "cancelled", "uncertain")
ROW_FINAL = {"complete", "failed", "uncertain", "released"}


def job_data(row):
    return serialize(row, "id", "project_id", "kind", "status", "progress", "result", "error",
                     "created_at", "updated_at", "cancel_requested")


def tick(job_id):
    stamp = now()
    with transaction() as db:
        changed = db.execute(update(Job).where(Job.id == job_id, Job.status.in_(ACTIVE), Job.next_at <= stamp,
                    (Job.lease_until.is_(None) | (Job.lease_until < stamp)))
                    .values(status="running", lease_until=stamp + timedelta(minutes=10))).rowcount
        if not changed:
            return
        job = db.get(Job, job_id)
        kind = job.kind
    try:
        if kind == "crawl":
            run_crawl(job_id)
        else:
            run_provider(job_id)
    except Exception:
        logger.exception("Background job failed", extra={"job_id": job_id})
        with transaction() as db:
            job = db.get(Job, job_id)
            job.lease_until = None
            job.status, job.next_at = "waiting", now() + timedelta(seconds=30)
            job.error = "A worker interrupted processing. Recovery is queued."


def run_crawl(job_id):
    with transaction() as db:
        job = db.get(Job, job_id)
        try:
            user = db.get(User, job.user_id)
            if not user or user.suspended:
                raise HTTPException(403, "The requesting account is unavailable.")
            project, _, _ = project_access(db, user, job.project_id, write=True)
        except HTTPException:
            job.status, job.error, job.lease_until = "cancelled", "Project access changed.", None
            return
        if job.cancel_requested:
            job.status, job.lease_until = "cancelled", None
            return
        website = job.request.get("website", project.website)

    def progress(value):
        with transaction() as db:
            job = db.get(Job, job_id)
            if job.cancel_requested:
                raise UnsafeURL("The audit was cancelled.")
            job.progress = value
            job.lease_until = now() + timedelta(minutes=10)

    try:
        metadata, pages = crawl(website, progress=progress)
        score, issues = audit_pages(website, metadata, pages)
    except UnsafeURL as error:
        with transaction() as db:
            job = db.get(Job, job_id)
            job.status, job.error = ("cancelled" if job.cancel_requested else "failed"), str(error)
            job.lease_until = None
        return
    with transaction() as db:
        job = db.get(Job, job_id)
        if job.cancel_requested:
            job.status, job.lease_until = "cancelled", None
            return
        row = Crawl(project_id=job.project_id, job_id=job.id, website=website, score=score,
                    metadata_json={**metadata, "issues": issues, "scoring_version": "geo-v1"})
        db.add(row)
        db.flush()
        for page in pages:
            db.add(Page(crawl_id=row.id, **page))
        for issue in issues:
            if issue["severity"] != "informational":
                recommendation(db, job.project_id, "website_audit", issue)
        job.status, job.progress, job.lease_until = "complete", 100, None
        job.result = {"crawl_id": row.id, "pages": len(pages), "score": score}


def cancel_remaining(db, job, rows, reason):
    for row in rows:
        if row.status == "reserved":
            row.status = "released"
            row.error = reason
        elif row.status == "submitting":
            row.status = "uncertain"
            row.error = "The submission outcome is uncertain and requires reconciliation."
            if job.request["lines"][row.line_number].get("prompt_id"):
                save_response(db, job, row, job.request["lines"][row.line_number], None, row.error)
    job.error = reason


def run_provider(job_id):
    with transaction() as db:
        job = db.get(Job, job_id)
        lines = job.request["lines"]
        rows = list(db.scalars(select(Usage).where(Usage.job_id == job_id).order_by(Usage.line_number)))
        user = db.get(User, job.user_id)
        config = flags(db)
        reason = None
        try:
            if not user or user.suspended:
                raise HTTPException(403, "The approving account is unavailable.")
            project, org, _ = project_access(db, user, job.project_id, write=True, admin=job.kind == "monitoring")
            if job.kind == "monitoring" and not config["scheduled_enabled"]:
                raise HTTPException(403, "Scheduled monitoring was disabled.")
            if job.kind == "monitoring":
                require_monitoring(db, org.id)
            if job.kind == "public_visibility" and not config["public_paid_enabled"]:
                raise HTTPException(403, "Public visibility collection was disabled.")
            if not config["paid_enabled"] or job.cancel_requested:
                raise HTTPException(403, "The run was cancelled or paid API calls were disabled.")
        except HTTPException as error:
            reason = error.detail
        if reason:
            lock_budgets(db)
            cancel_remaining(db, job, rows, reason)
            for released in rows:
                close_usage(db, released)
        row = next((item for item in rows if item.status == "submitting"), None)
        if row:
            row.status = "uncertain"
            row.error = "A worker stopped during submission. Review the provider account before retrying."
            line = lines[row.line_number]
            if line.get("prompt_id"):
                save_response(db, job, row, line, None, row.error)
        row = next((item for item in rows if item.status in {"reserved", "submitted"}), None)
        if not row:
            finish(job, rows, lines)
            return
        line = lines[row.line_number]
        row_id, task_id = row.id, row.task_id
        if row.status == "reserved":
            lock_budgets(db)
            try:
                db.refresh(project)
                db.refresh(org)
                project_access(db, user, job.project_id, write=True, admin=job.kind == "monitoring")
                if job.kind == "public_visibility" and not flags(db)["public_paid_enabled"]:
                    raise HTTPException(403, "Public visibility collection was disabled.")
                check_provider(db, row.provider)
                ensure_budget(db, project, org, job.user_id)
                plan = active_plan(db, org.id)
                if get_settings().enforce_customer_credits and job.kind != "public_visibility":
                    unavailable = db.scalar(select(CreditHold.id).join(CreditLot).outerjoin(
                        Subscription, CreditLot.subscription_id == Subscription.id).where(CreditHold.usage_id == row.id,
                        ((CreditLot.expires_at <= now()) | Subscription.status.in_(("suspended", "cancelled", "expired")))).limit(1))
                    held = db.scalar(select(CreditHold.id).where(CreditHold.usage_id == row.id,
                                     CreditHold.state == "reserved").limit(1))
                    if unavailable or not held:
                        raise HTTPException(409, "This run no longer has an eligible credit reservation.")
                if line.get("platform") and (line["platform"] not in org.platform_access or line["platform"] not in project.platforms):
                    raise HTTPException(403, "Platform access changed.")
                if line.get("platform") and plan and line["platform"] not in plan.platforms:
                    raise HTTPException(403, "The current plan does not include the selected platform.")
                if line.get("prompt_id") and not db.scalar(select(Prompt.id).where(
                    Prompt.id == line["prompt_id"], Prompt.project_id == project.id, Prompt.approved.is_(True),
                    Prompt.active.is_(True), Prompt.archived.is_(False), Prompt.text == line["text"]
                )):
                    raise HTTPException(409, "Prompt approval or content changed before execution.")
                count = db.scalar(select(func.count()).select_from(Usage).join(Job, Job.id == Usage.job_id)
                                  .where(Usage.status == "submitting", Job.lease_until > now()))
                if count >= get_settings().max_concurrent_api_requests:
                    wait(job, 5)
                    return
            except HTTPException as error:
                row.status, row.error = "released", error.detail
                close_usage(db, row)
                job.error = error.detail
                wait(job, 0)
                return
            row.status, row.request_at = "submitting", now()
        elif row.request_at and now() - row.request_at > timedelta(hours=73):
            row.status, row.error = "uncertain", "The provider polling deadline expired. Reconcile with the provider."
            if line.get("prompt_id"):
                save_response(db, job, row, line, None, row.error)
            wait(job, 0)
            return

    provider = PROVIDERS[line["provider"]]
    try:
        result = provider.poll(line, task_id) if task_id else provider.submit(line, row_id)
    except ProviderError as error:
        with transaction() as db:
            lock_budgets(db)
            job, row = db.get(Job, job_id), db.get(Usage, row_id)
            row.error = str(error)
            if task_id and error.uncertain:
                row.raw = {**(row.raw or {}), "poll_errors": (row.raw or {}).get("poll_errors", 0) + 1}
                retry = row.raw["poll_errors"]
                wait(job, min(300, 15 * (2 ** min(retry, get_settings().api_max_retries + 2))))
                return
            row.status = "uncertain" if error.uncertain else "failed"
            row.actual = None if error.uncertain else 0
            if error.raw is not None:
                row.raw = {**(row.raw or {}), "error": error.raw}
            if line.get("prompt_id"):
                save_response(db, job, row, line, None, str(error))
            close_usage(db, row)
            wait(job, 0)
        return
    with transaction() as db:
        lock_budgets(db)
        job, row = db.get(Job, job_id), db.get(Usage, row_id)
        row.task_id = result.task_id or task_id
        if result.state == "submitted":
            row.status = "submitted"
            if not task_id:
                row.raw = {"submission": result.raw}
            attempt = (row.raw or {}).get("poll_attempts", 0) + int(bool(task_id))
            row.raw = {**(row.raw or {}), "poll_attempts": attempt, "poll_errors": 0}
            wait(job, min(300, 15 * (2 ** min(attempt, 5))))
            return
        row.raw = {**(row.raw or {}), "result": result.raw}
        row.actual = result.actual
        if row.actual is None and line.get("method") == "consumer_interface":
            row.actual = money(row.raw.get("submission", {}).get("cost"))
        row.status = result.state
        row.error = None if result.state == "complete" else "The provider rejected or failed the request."
        if line.get("prompt_id"):
            response = save_response(db, job, row, line, result.raw if result.state == "complete" else None, row.error)
            if response.status == "failed":
                row.status, row.error = "failed", response.error
        elif result.state == "complete":
            data = save_enrichment(db, job, row, line, result.raw) if line["provider"] == "openai" else discovery_data(job.kind, result.raw)
            job.result = {**job.result, **data}
        close_usage(db, row)
        rows = list(db.scalars(select(Usage).where(Usage.job_id == job_id)))
        if all(item.status in ROW_FINAL for item in rows):
            finish(job, rows, lines)
        else:
            job.progress = round(100 * sum(item.status in ROW_FINAL for item in rows) / max(1, len(rows)))
            wait(job, 0)


def wait(job, seconds):
    job.status, job.lease_until, job.next_at = "waiting", None, now() + timedelta(seconds=seconds)


def finish(job, rows, lines):
    success = sum(row.status == "complete" for row in rows)
    if any(row.status == "uncertain" for row in rows):
        status = "uncertain"
    elif job.cancel_requested or all(row.status == "released" for row in rows):
        status = "cancelled"
    else:
        status = "complete" if success == len(rows) else "partial" if success else "failed"
    job.status, job.progress, job.lease_until = status, 100, None
    job.result = {**job.result, "succeeded": success, "failed": sum(row.status == "failed" for row in rows),
                  "cached_response_ids": [line["cached_response_id"] for line in lines if line.get("cached_response_id")]}
    if status in {"failed", "partial", "uncertain"}:
        job.error = next((row.error for row in rows if row.error), job.error)


def public_crawl(check_id):
    with transaction() as db:
        changed = db.execute(update(PublicCheck).where(PublicCheck.id == check_id, PublicCheck.status == "queued")
                             .values(status="running")).rowcount
        if not changed:
            return
        website = db.get(PublicCheck, check_id).website
        enabled = flags(db)["checker_enabled"]
    pages = []
    try:
        if not enabled:
            raise UnsafeURL("The public audit is currently disabled.")
        metadata, pages = crawl(website, max_pages=3)
        score, issues = audit_pages(website, metadata, pages)
        data = {"score": score, "issues": issues[:6], "pages": len(pages), "method": "public_website_audit"}
        status = "complete"
    except UnsafeURL as error:
        data, status = {"error": str(error)}, "failed"
    with transaction() as db:
        row = db.get(PublicCheck, check_id)
        if not row:
            return
        if status == "complete" and row.visibility_requested:
            try:
                with db.begin_nested():
                    stage_visibility(db, row, pages)
            except HTTPException as error:
                data["visibility_error"] = str(error.detail)
        row.status, row.data = status, data
        job_id = row.visibility_job_id
    if job_id and get_settings().queue_mode == "inline":
        tick(job_id)
