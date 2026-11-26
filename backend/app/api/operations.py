import secrets
from datetime import timedelta
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import Response as HTTPResponse
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import database, now
from app.core.security import audit, client_ip, current_user, digest, project_access, rate_limit
from app.crawlers.urls import site_host, validated_website
from app.integrations.registry import PLATFORM_CAPABILITIES
from app.models import Citation, Contact, Crawl, Entity, Estimate, Job, Page, Project, Prompt, PublicCheck, Recommendation, Report, Response, Schedule, Share
from app.schemas import Approval, ContactInput, Correction, EstimateInput, Method, Platform, PublicInput, RecommendationStatus, ReportInput, ScheduleInput
from app.services.analytics import analytics, response_detail, response_query, response_rows
from app.services.billing import approve, check_provider, estimate, estimate_data, flags, lock_budgets
from app.services.credits import active_plan, require_balance, require_monitoring, sync_due
from app.services.public_checker import result_for_check, validate_captcha
from app.services.reporting import export
from app.services.scheduling import next_run
from app.services.work import ACTIVE, job_data
from app.utils.records import dollars, require, serialize
from app.workers.celery import enqueue

router = APIRouter(tags=["Collection and analytics"])


@router.get("/platforms")
def platforms():
    return PLATFORM_CAPABILITIES


@router.post("/projects/{project_id}/estimates", status_code=201)
def new_estimate(project_id: str, body: EstimateInput, user=Depends(current_user), db: Session = Depends(database)):
    project, org, _ = project_access(db, user, project_id, write=True)
    rate_limit(f"estimate:{user.id}", 60)
    return estimate_data(estimate(db, project, org, user, body), db)


@router.post("/projects/{project_id}/runs", status_code=202)
def run(project_id: str, body: Approval, tasks: BackgroundTasks, user=Depends(current_user), db: Session = Depends(database)):
    project, org, _ = project_access(db, user, project_id, write=True)
    job = approve(db, project, org, user.id, body.estimate_id)
    db.commit()
    if job.status in ACTIVE:
        tasks.add_task(enqueue, job.id)
    return job_data(job)


@router.get("/jobs/{project_id}")
def jobs(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return [job_data(row) for row in db.scalars(select(Job).where(Job.project_id == project_id)
                                              .order_by(Job.created_at.desc()).limit(50))]


@router.get("/jobs/{project_id}/{job_id}")
def job_status(project_id: str, job_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return job_data(require(db.scalar(select(Job).where(Job.id == job_id, Job.project_id == project_id))))


@router.post("/jobs/{project_id}/{job_id}/cancel")
def cancel_job(project_id: str, job_id: str, tasks: BackgroundTasks, user=Depends(current_user), db: Session = Depends(database)):
    _, org, _ = project_access(db, user, project_id, write=True)
    job = require(db.scalar(select(Job).where(Job.id == job_id, Job.project_id == project_id).with_for_update()))
    if job.status in ACTIVE:
        job.cancel_requested = True
        if job.status in {"queued", "waiting"}:
            job.next_at = now()
        audit(db, "analysis.cancel_requested", user.id, org.id, job.id)
    db.commit()
    tasks.add_task(enqueue, job.id)
    return job_data(job)


@router.post("/audits/{project_id}", status_code=202)
def start_crawl(project_id: str, tasks: BackgroundTasks, user=Depends(current_user), db: Session = Depends(database)):
    project, org, _ = project_access(db, user, project_id, write=True)
    rate_limit(f"crawl:{user.id}", 15)
    lock_budgets(db)
    db.scalar(select(Project.id).where(Project.id == project_id).with_for_update())
    active = db.scalar(select(Job).where(Job.project_id == project_id, Job.kind == "crawl",
                         Job.status.in_(ACTIVE)).limit(1))
    if active:
        return job_data(active)
    cached = db.scalar(select(Job).join(Crawl, Crawl.job_id == Job.id).where(
                      Job.project_id == project_id, Crawl.website == project.website,
                      Job.status == "complete", Crawl.created_at > now() - timedelta(hours=1))
                      .order_by(Crawl.created_at.desc()).limit(1))
    if cached:
        return job_data(cached)
    plan = active_plan(db, org.id)
    if plan:
        start = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        usage = db.scalar(select(func.count()).select_from(Job).join(Project, Job.project_id == Project.id).where(
                           Project.org_id == org.id, Job.kind == "crawl", Job.created_at >= start,
                           Job.status.in_((*ACTIVE, "complete"))))
        if usage >= plan.audit_limit:
            raise HTTPException(409, "The workspace has reached its monthly website audit allowance.")
    job = Job(project_id=project_id, user_id=user.id, kind="crawl", request={"website": project.website})
    db.add(job)
    db.flush()
    audit(db, "website.audit_requested", user.id, org.id, project_id)
    db.commit()
    tasks.add_task(enqueue, job.id)
    return job_data(job)


@router.get("/audits/{project_id}")
def audits(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    row = db.scalar(select(Crawl).where(Crawl.project_id == project_id).order_by(Crawl.created_at.desc()).limit(1))
    if not row:
        return None
    pages = [serialize(page, "id", "url", "depth", "status", "content_hash", "data") for page in
             db.scalars(select(Page).where(Page.crawl_id == row.id).order_by(Page.depth, Page.url))]
    return {**serialize(row, "id", "created_at", "score", "website"), "meta": row.metadata_json, "pages": pages}


def project_analytics(project_id, method, platform, start, end, country, language, user, db, **filters):
    project, _, _ = project_access(db, user, project_id)
    if platform == "claude" and method == "consumer_interface":
        raise HTTPException(422, "Claude collection is available through model replies.")
    return analytics(db, project, method, platform, start, end, country, language, **filters)


@router.get("/visibility/{project_id}")
def visibility(project_id: str, method: Method = "model_api", platform: Platform | None = None,
               start: str | None = None, end: str | None = None, country: str | None = None, language: str | None = None,
               topic: str | None = Query(None, max_length=120), prompt_id: str | None = Query(None, max_length=36),
               tag: str | None = Query(None, max_length=120),
               user=Depends(current_user), db: Session = Depends(database)):
    return project_analytics(project_id, method, platform, start, end, country, language, user, db, topic=topic, prompt_id=prompt_id, tag=tag)


@router.get("/citations/{project_id}")
def citations(project_id: str, method: Method = "model_api", platform: Platform | None = None,
              start: str | None = None, end: str | None = None, user=Depends(current_user), db: Session = Depends(database)):
    data = project_analytics(project_id, method, platform, start, end, None, None, user, db)
    return {key: data[key] for key in ("domains", "cited_pages", "method", "provider", "last_updated")}


@router.get("/sentiment/{project_id}")
def sentiment(project_id: str, method: Method = "model_api", platform: Platform | None = None,
              start: str | None = None, end: str | None = None, user=Depends(current_user), db: Session = Depends(database)):
    data = project_analytics(project_id, method, platform, start, end, None, None, user, db)
    return {"sentiment": data["metrics"]["sentiment"], "competitors": data["competitors"], "trend": data["trend"]}


@router.get("/ai-responses/{project_id}")
def responses(project_id: str, method: Method | None = None, platform: Platform | None = None,
              start: str | None = None, end: str | None = None, country: str | None = None, language: str | None = None,
              search: str = "", model: str = "", prompt_id: str = "", sentiment: str = "", brand_detected: bool | None = None,
              competitor_detected: bool | None = None, cited: bool | None = None, offset: int = Query(0, ge=0),
              limit: int = Query(25, ge=1, le=100), user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    query = response_query(project_id, method, platform, start, end, country, language)
    if search:
        query = query.where(Response.answer.icontains(search[:200], autoescape=True) |
                            Response.prompt_text.icontains(search[:200], autoescape=True))
    if model:
        query = query.where(Response.model == model)
    if prompt_id:
        query = query.where(Response.prompt_id == prompt_id)
    if sentiment:
        query = query.where(exists().where(Entity.response_id == Response.id, Entity.kind == "brand", Entity.sentiment == sentiment))
    for value, kind in [(brand_detected, "brand"), (competitor_detected, "competitor")]:
        rule = exists().where(Entity.response_id == Response.id, Entity.kind == kind)
        if value is not None:
            query = query.where(rule if value else ~rule)
    if cited is not None:
        rule = exists().where(Citation.response_id == Response.id, Citation.kind == "provider")
        query = query.where(rule if cited else ~rule)
    rows = list(db.scalars(query.order_by(Response.created_at.desc(), Response.id).offset(offset).limit(limit + 1)))
    return {"items": response_rows(db, rows[:limit]), "next_offset": offset + limit if len(rows) > limit else None}


@router.get("/ai-responses/{project_id}/{response_id}")
def response_page(project_id: str, response_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    response = require(db.scalar(select(Response).where(Response.id == response_id, Response.project_id == project_id)))
    return response_detail(db, response, True)


@router.patch("/ai-responses/{project_id}/{response_id}/entities/{entity_id}")
def correct_entity(project_id: str, response_id: str, entity_id: str, body: Correction,
                   user=Depends(current_user), db: Session = Depends(database)):
    _, org, _ = project_access(db, user, project_id, admin=True)
    entity = require(db.scalar(select(Entity).join(Response, Entity.response_id == Response.id).where(
                               Response.project_id == project_id, Response.id == response_id, Entity.id == entity_id)))
    for key, value in body.model_dump().items():
        setattr(entity, key, value or (True if key == "recommended" and body.position else value))
    audit(db, "analytics.entity_corrected", user.id, org.id, entity.id, **body.model_dump())
    return {"ok": True}


@router.get("/recommendations/{project_id}")
def recommendations(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return [{**row.data, **serialize(row, "id", "origin", "status", "created_at")} for row in db.scalars(
            select(Recommendation).where(Recommendation.project_id == project_id).order_by(Recommendation.created_at.desc()).limit(200))]


@router.patch("/recommendations/{project_id}/{recommendation_id}")
def update_recommendation(project_id: str, recommendation_id: str, body: RecommendationStatus,
                          user=Depends(current_user), db: Session = Depends(database)):
    _, org, _ = project_access(db, user, project_id, write=True)
    row = require(db.scalar(select(Recommendation).where(Recommendation.id == recommendation_id, Recommendation.project_id == project_id)))
    row.status = body.status
    audit(db, "recommendation.status_changed", user.id, org.id, row.id, status=row.status)
    return {"ok": True}


def schedule_data(row):
    return {**serialize(row, "frequency", "every_days", "time_zone", "local_hour", "method", "platforms", "enabled", "next_at", "last_error"),
            "ceiling_usd": None if get_settings().enforce_customer_credits else dollars(row.ceiling),
            "credits_per_run": sum(line.get("credits", 0) for line in row.approved_lines)}


@router.get("/monitoring/{project_id}")
def schedule_get(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    row = db.scalar(select(Schedule).where(Schedule.project_id == project_id))
    return {"schedule": schedule_data(row) if row else None, "operator_enabled": flags(db)["scheduled_enabled"]}


@router.put("/monitoring/{project_id}")
def schedule_set(project_id: str, body: ScheduleInput, user=Depends(current_user), db: Session = Depends(database)):
    project, org, _ = project_access(db, user, project_id, admin=True)
    lock_budgets(db)
    row = db.scalar(select(Schedule).where(Schedule.project_id == project_id))
    if not body.enabled:
        if row:
            row.enabled, row.next_at = False, None
            audit(db, "monitoring.paused", user.id, org.id, project.id)
        return {"schedule": schedule_data(row) if row else None, "operator_enabled": flags(db)["scheduled_enabled"]}
    if not flags(db)["scheduled_enabled"]:
        raise HTTPException(503, "Scheduled monitoring is disabled by the platform operator.")
    require_monitoring(db, org.id)
    if not body.authorized or not body.estimate_id:
        raise HTTPException(422, "A fresh, explicitly approved recurring analysis estimate is required.")
    approval = db.get(Estimate, body.estimate_id)
    if not approval or approval.kind != "analysis" or approval.project_id != project.id or approval.user_id != user.id or approval.expires_at <= now():
        raise HTTPException(422, "Create a fresh recurring analysis estimate first.")
    if not approval.ceiling or any(not line["ceiling"] for line in approval.lines):
        raise HTTPException(422, "Estimate recurring execution using force refresh.")
    if get_settings().enforce_customer_credits:
        sync_due(db, org.id)
        if any("credits" not in line for line in approval.lines):
            raise HTTPException(409, "Create a fresh estimate for recurring credits.")
        require_balance(db, org.id, sum(line["credits"] for line in approval.lines))
    check_provider(db, "dataforseo")
    try:
        ZoneInfo(body.time_zone)
    except (ValueError, ZoneInfoNotFoundError):
        raise HTTPException(422, "Use an IANA time zone such as Asia/Kolkata.") from None
    row = row or Schedule(project_id=project_id)
    row.user_id, row.enabled = user.id, True
    row.frequency, row.every_days, row.time_zone, row.local_hour = body.frequency, body.every_days, body.time_zone, body.local_hour
    row.method, row.platforms = approval.lines[0]["method"], sorted({line["platform"] for line in approval.lines})
    row.approved_lines, row.ceiling = approval.lines, approval.ceiling
    row.next_at = next_run(now(), row.time_zone, row.frequency, row.local_hour, row.every_days)
    row.last_error = None
    db.add(row)
    db.flush()
    audit(db, "monitoring.authorized", user.id, org.id, project.id, ceiling_usd=dollars(row.ceiling))
    return {"schedule": schedule_data(row), "operator_enabled": True}


@router.get("/reports/{project_id}")
def reports(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return [serialize(row, "id", "title", "created_at") for row in db.scalars(
            select(Report).where(Report.project_id == project_id).order_by(Report.created_at.desc()).limit(50))]


@router.post("/reports/{project_id}", status_code=201)
def create_report(project_id: str, body: ReportInput, user=Depends(current_user), db: Session = Depends(database)):
    project, org, _ = project_access(db, user, project_id, write=True)
    rate_limit(f"report:{user.id}", 30)
    if body.platform == "claude" and body.method == "consumer_interface":
        raise HTTPException(422, "Claude collection is available through model replies.")
    data = analytics(db, project, body.method, body.platform, body.start, body.end, body.country, body.language,
                     topic=body.topic, prompt_id=body.prompt_id, tag=body.tag)
    latest = db.scalar(select(Crawl).where(Crawl.project_id == project_id).order_by(Crawl.created_at.desc()).limit(1))
    data["audit_issues"] = (latest.metadata_json.get("issues", [])[:50] if latest else [])
    data["recommendations"] = [row.data for row in db.scalars(select(Recommendation).where(
        Recommendation.project_id == project_id, Recommendation.status != "dismissed").limit(30))]
    data["organization"] = org.name
    plan = active_plan(db, org.id)
    can_brand = not get_settings().enforce_customer_credits or plan is None or plan.policies.get("branded_reports")
    data["organization_logo"] = org.logo_url if can_brand else None
    if body.summary_job_id:
        summary = require(db.scalar(select(Job).where(Job.id == body.summary_job_id, Job.project_id == project_id,
                                 Job.kind == "enrichment", Job.status == "complete")), "Approved report summary does not exist.")
        if summary.result.get("purpose") != "summary" or not summary.result.get("summary"):
            raise HTTPException(422, "Select a completed job that generated a report summary.")
        data["executive_summary"] = summary.result["summary"]
    row = Report(project_id=project_id, user_id=user.id, title=body.title.strip(), snapshot=data)
    db.add(row)
    db.flush()
    audit(db, "report.created", user.id, org.id, row.id)
    return serialize(row, "id", "title", "created_at")


def download(row, format):
    result, mime = export(row.title, row.snapshot, format)
    return HTTPResponse(result, media_type=mime, headers={
        "Content-Disposition": f'attachment; filename="signalbase-{row.id[:8]}.{format}"', "Cache-Control": "private, no-store"})


@router.get("/reports/{project_id}/{report_id}/download/{format}")
def report_download(project_id: str, report_id: str, format: Literal["csv", "xlsx", "pdf"],
                    user=Depends(current_user), db: Session = Depends(database)):
    _, org, _ = project_access(db, user, project_id)
    row = require(db.scalar(select(Report).where(Report.id == report_id, Report.project_id == project_id)))
    audit(db, "report.downloaded", user.id, org.id, row.id, format=format)
    return download(row, format)


@router.post("/reports/{project_id}/{report_id}/share")
def share_report(project_id: str, report_id: str, user=Depends(current_user), db: Session = Depends(database)):
    _, org, _ = project_access(db, user, project_id, admin=True)
    row = require(db.scalar(select(Report).where(Report.id == report_id, Report.project_id == project_id)))
    token = secrets.token_urlsafe(32)
    share = Share(report_id=row.id, token_hash=digest(token), expires_at=now() + timedelta(days=7))
    db.add(share)
    db.flush()
    audit(db, "report.share_created", user.id, org.id, row.id, share_id=share.id)
    return {"share_id": share.id, "token": token, "expires_at": serialize(share, "expires_at")["expires_at"]}


@router.get("/reports/{project_id}/{report_id}/shares")
def shared_links(project_id: str, report_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, admin=True)
    require(db.scalar(select(Report.id).where(Report.id == report_id, Report.project_id == project_id)))
    rows = db.scalars(select(Share).where(Share.report_id == report_id, Share.expires_at > now())
                     .order_by(Share.created_at.desc()).limit(100))
    return [serialize(row, "id", "created_at", "expires_at") for row in rows]


@router.delete("/reports/{project_id}/{report_id}/share/{share_id}")
def revoke_share(project_id: str, report_id: str, share_id: str, user=Depends(current_user), db: Session = Depends(database)):
    _, org, _ = project_access(db, user, project_id, admin=True)
    share = require(db.scalar(select(Share).join(Report, Share.report_id == Report.id)
                              .where(Share.id == share_id, Report.id == report_id, Report.project_id == project_id)))
    db.delete(share)
    audit(db, "report.share_revoked", user.id, org.id, report_id)
    return {"ok": True}


@router.get("/shared-reports/{token}/{format}")
def shared_report(token: str, format: Literal["csv", "xlsx", "pdf"], request: Request, db: Session = Depends(database)):
    rate_limit(f"report-share:{client_ip(request)}", 60)
    row = require(db.scalar(select(Report).join(Share, Share.report_id == Report.id)
                            .where(Share.token_hash == digest(token), Share.expires_at > now())), "This report link is invalid or expired.")
    project = db.get(Project, row.project_id)
    from app.models import Organization
    org = db.get(Organization, project.org_id)
    if project.archived or org.suspended:
        raise HTTPException(404, "This report link is unavailable.")
    audit(db, "report.shared_download", org=org.id, target=row.id, format=format)
    return download(row, format)


@router.get("/public/checks/config")
def checker_config(db: Session = Depends(database)):
    config = flags(db)
    return {"paid_samples": config["public_paid_enabled"] and config["dataforseo_enabled"],
            "captcha_site_key": get_settings().turnstile_site_key if config["checker_enabled"] else ""}


@router.post("/public/checks", status_code=202)
def public_check(body: PublicInput, request: Request, tasks: BackgroundTasks, db: Session = Depends(database)):
    config = flags(db)
    if not config["checker_enabled"]:
        raise HTTPException(503, "The public website audit is currently disabled. Run a project audit from your workspace.")
    rate_limit(f"public-check:{client_ip(request)}", 4, 3600)
    rate_limit("public-check:global", 80, 86400)
    if body.email:
        rate_limit(f"public-check:account:{body.email.lower()}", 4, 3600)
    if body.include_visibility:
        if not config["public_paid_enabled"]:
            raise HTTPException(503, "The optional AI visibility sample is disabled.")
        if not body.email:
            raise HTTPException(422, "Enter a business email for the optional visibility sample.")
        check_provider(db, "dataforseo")
    validate_captcha(body.captcha_token)
    website = validated_website(body.website)
    domain = site_host(website)
    lock_budgets(db)
    row = db.scalar(select(PublicCheck).where(PublicCheck.domain == domain))
    if row and row.expires_at > now():
        if body.include_visibility and (not row.visibility_requested or row.brand.casefold() != body.brand.casefold()):
            raise HTTPException(409, "This domain has a recent check. Open its cached website audit or try again tomorrow.")
        return {"id": row.id, "status": row.status}
    if row:
        db.delete(row)
        db.flush()
    row = PublicCheck(domain=domain, website=website, brand=body.brand, visibility_requested=body.include_visibility,
                      expires_at=now() + timedelta(hours=24))
    db.add(row)
    db.flush()
    db.commit()
    tasks.add_task(enqueue, row.id, True)
    return {"id": row.id, "status": "queued"}


@router.get("/public/checks/{check_id}")
def public_check_result(check_id: str, db: Session = Depends(database)):
    if not flags(db)["checker_enabled"]:
        raise HTTPException(503, "The public website audit is disabled.")
    row = require(db.scalar(select(PublicCheck).where(PublicCheck.id == check_id, PublicCheck.expires_at > now())))
    status, data = result_for_check(db, row)
    return {"id": row.id, "domain": row.domain, "status": status, "data": data}


@router.post("/public/contact", status_code=201)
def contact(body: ContactInput, request: Request, db: Session = Depends(database)):
    rate_limit(f"contact:{client_ip(request)}", 5, 3600)
    db.add(Contact(name=body.name, email=str(body.email), message=body.message))
    return {"ok": True}
