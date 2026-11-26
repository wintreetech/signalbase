import hashlib
import json
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select, update

from app.core.config import get_settings
from app.core.database import now
from app.core.security import audit
from app.integrations.dataforseo import provider_endpoint
from app.models import ApplicationSetting, Brand, Crawl, Entity, Estimate, Job, Page, Project, Prompt, Response, Topic, Usage, User
from app.services.credits import active_plan, require_balance, reserve_credits, sync_due
from app.services.pricing import line_credits, weights
from app.utils.records import dollars, micro, serialize

PRICING_VERSION = "operator-v1"
CHARGEABLE = ("reserved", "submitting", "submitted", "complete", "failed", "uncertain")
OUTSTANDING = ("reserved", "submitting", "submitted", "uncertain")


def flags(db):
    settings = get_settings()
    row = db.get(ApplicationSetting, "limits", populate_existing=True)
    values = row.value if row else {}
    return {"paid_enabled": settings.enable_paid_api_calls and values.get("paid_enabled", True),
            "scheduled_enabled": settings.enable_scheduled_monitoring and values.get("scheduled_enabled", True),
            "checker_enabled": settings.enable_public_free_checker and values.get("checker_enabled", True),
            "public_paid_enabled": settings.enable_paid_api_calls and settings.enable_public_free_checker
                and settings.enable_public_paid_checker and settings.public_checker_daily_api_spend_usd > 0
                and values.get("paid_enabled", True) and values.get("checker_enabled", True)
                and values.get("public_paid_enabled", True),
            "dataforseo_enabled": settings.dataforseo_enabled and values.get("dataforseo_enabled", True),
            "openai_enabled": settings.openai_enabled and values.get("openai_enabled", True),
            "daily_limit_usd": min(settings.max_daily_api_spend_usd, values.get("daily_limit_usd", settings.max_daily_api_spend_usd)),
            "monthly_limit_usd": min(settings.max_monthly_api_spend_usd, values.get("monthly_limit_usd", settings.max_monthly_api_spend_usd))}


def lock_budgets(db):
    result = db.execute(update(ApplicationSetting).where(ApplicationSetting.key == "budget_lock")
                        .values(value={"locked": True}))
    if result.rowcount != 1:
        raise HTTPException(503, "Budget coordination is unavailable. Run database migrations.")


def check_provider(db, provider, require_enabled=True):
    settings = get_settings()
    config = flags(db)
    if require_enabled and not config["paid_enabled"]:
        raise HTTPException(503, "Paid provider requests are disabled by the platform operator.")
    if not config[f"{provider}_enabled"]:
        raise HTTPException(503, f"{provider} is disabled by the platform operator.")
    if provider == "dataforseo" and not (settings.dataforseo_login and settings.dataforseo_password):
        raise HTTPException(503, "Configure DataForSEO account credentials in the backend.")
    if provider == "openai" and not (settings.openai_api_key and settings.openai_model):
        raise HTTPException(503, "Configure the OpenAI API key and the OpenAI model in the backend.")


def analysis_lines(db, project, org, body):
    settings = get_settings()
    platforms = list(dict.fromkeys(body.platforms or project.platforms))
    plan = active_plan(db, org.id)
    allowed = set(org.platform_access) & (set(plan.platforms) if plan else set(org.platform_access))
    if not set(platforms).issubset(set(project.platforms) & allowed):
        raise HTTPException(422, "Select a platform enabled for this project and workspace.")
    if body.method == "consumer_interface" and "claude" in platforms:
        raise HTTPException(422, "Consumer-interface collection supports ChatGPT and Gemini.")
    statement = select(Prompt).where(Prompt.project_id == project.id, Prompt.approved.is_(True),
                                      Prompt.active.is_(True), Prompt.archived.is_(False))
    if body.prompt_ids:
        statement = statement.where(Prompt.id.in_(body.prompt_ids))
    prompts = list(db.scalars(statement.order_by(Prompt.id)))
    if not prompts or (body.prompt_ids and {p.id for p in prompts} != set(body.prompt_ids)):
        raise HTTPException(422, "Approve and activate every selected prompt before estimating a run.")
    if len(prompts) > 100:
        raise HTTPException(422, "Select up to 100 prompts per run.")
    scraper = body.method == "consumer_interface"
    ceiling = settings.scraper_ceiling_usd if scraper else settings.model_ceiling_usd
    if not ceiling:
        raise HTTPException(503, "Configure a provider cost ceiling for this collection method.")
    lines = []
    cache_since = now() - timedelta(hours=settings.report_cache_ttl_hours)
    for platform in platforms:
        model = getattr(settings, f"dataforseo_{platform}_model") if not scraper else None
        if not scraper and not model:
            raise HTTPException(503, f"Configure the {platform} DataForSEO model before collecting model replies.")
        for prompt in prompts:
            if len(prompt.text) > (2000 if scraper else 500):
                raise HTTPException(422, "A selected prompt exceeds this provider's character limit.")
            topic = db.get(Topic, prompt.topic_id) if prompt.topic_id else None
            line = {"provider": "dataforseo", "platform": platform, "method": body.method, "model": model,
                    "prompt_id": prompt.id, "text": prompt.text, "topic": topic.name if topic else None,
                    "country": project.country if scraper else None, "language": project.language,
                    "web_search": True if scraper else body.web_search, "endpoint": provider_endpoint(platform, body.method),
                    "ceiling": micro(ceiling)}
            if body.use_cache and not body.force_refresh:
                cached = db.scalar(select(Response.id).where(Response.project_id == project.id, Response.prompt_id == prompt.id,
                    Response.platform == platform, Response.method == body.method, Response.prompt_text == prompt.text,
                    Response.country == line["country"], Response.language == line["language"],
                    Response.web_search == line["web_search"], Response.status == "complete",
                    Response.created_at >= cache_since, *((Response.model == model,) if model else ()))
                    .order_by(Response.created_at.desc()).limit(1))
                if cached:
                    line["cached_response_id"], line["ceiling"] = cached, 0
            lines.append(line)
    return lines


def enrichment_line(db, project, body):
    settings = get_settings()
    if not settings.openai_ceiling_usd:
        raise HTTPException(503, "Configure OPENAI_CEILING_USD before authorizing AI enrichment.")
    brand = db.scalar(select(Brand).where(Brand.project_id == project.id))
    pages = db.scalars(select(Page).join(Crawl, Page.crawl_id == Crawl.id)
                       .where(Crawl.project_id == project.id, Page.status == 200).order_by(Page.created_at.desc()).limit(3))
    responses = db.scalars(select(Response).where(Response.project_id == project.id, Response.status == "complete")
                           .order_by(Response.created_at.desc()).limit(5))
    context = {"purpose": body.purpose, "brand": brand.name, "domain": project.domain, "country": project.country,
               "language": project.language, "audience": project.audience, "industry": project.industry,
               "category": project.category, "products": project.products[:10],
               "website_evidence": [{"url": page.url, "text": page.data.get("text", "")[:1000]} for page in pages],
               "answer_evidence": [{"id": row.id, "prompt": row.prompt_text, "answer": row.answer[:1200],
                                    "entities": list(db.scalars(select(Entity.name).where(Entity.response_id == row.id)))[:12]}
                                   for row in responses]}
    if body.purpose in {"summary", "sentiment"} and not context["answer_evidence"]:
        raise HTTPException(422, "Collect at least one usable AI answer before requesting this analysis.")
    return {"provider": "openai", "endpoint": "/v1/responses", "model": settings.openai_model,
            "purpose": body.purpose, "ceiling": micro(settings.openai_ceiling_usd), "payload": context}


def discovery_line(db, project, body):
    settings = get_settings()
    brand = db.scalar(select(Brand).where(Brand.project_id == project.id))
    if body.kind == "keywords":
        approved = list(db.scalars(select(Prompt.text).where(Prompt.project_id == project.id,
            Prompt.approved.is_(True), Prompt.active.is_(True), Prompt.archived.is_(False)).limit(10)))
        words = list(dict.fromkeys([value[:250] for value in [project.category, *project.products[:5], *approved] if value]))
        if not words:
            raise HTTPException(422, "Add a category, products, or approved prompts for demand research.")
        ceiling = settings.keyword_ceiling_usd
        payload = {"keywords": words, "location_name": project.country, "language_code": project.language}
        path = "ai_keyword_data/keywords_search_volume/live"
    else:
        ceiling = settings.mentions_ceiling_usd
        payload = {"target": [{"keyword": brand.name, "search_scope": ["answer"], "search_filter": "include"}],
                   "platform": "chat_gpt", "location_code": 2840, "language_code": "en", "limit": 10}
        path = "llm_mentions/search_mentions/live"
    if not ceiling:
        raise HTTPException(503, f"Configure the {body.kind} pricing ceiling before authorizing this data request.")
    return {"provider": "dataforseo", "endpoint": path, "payload": payload, "ceiling": micro(ceiling)}


def estimate(db, project, org, user, body):
    if body.kind == "analysis":
        lines = analysis_lines(db, project, org, body)
    elif body.kind == "enrichment":
        lines = [enrichment_line(db, project, body)]
    else:
        lines = [discovery_line(db, project, body)]
    rules = weights(db)
    lines = [{**line, "credits": line_credits(rules, line, body.kind)} for line in lines]
    row = Estimate(project_id=project.id, user_id=user.id, kind=body.kind, lines=lines,
                   ceiling=sum(line["ceiling"] for line in lines), pricing_version=PRICING_VERSION,
                   expires_at=now() + timedelta(minutes=30))
    db.add(row)
    db.flush()
    return row


def estimate_data(row, db):
    providers = {line["provider"] for line in row.lines if line["ceiling"]}
    error = None
    for provider in providers:
        try:
            check_provider(db, provider)
        except HTTPException as exc:
            error = exc.detail
            break
    enforced = get_settings().enforce_customer_credits
    credits = sum(line.get("credits", 0) for line in row.lines)
    if enforced and not error and credits:
        project = db.get(Project, row.project_id)
        try:
            require_balance(db, project.org_id, credits)
        except HTTPException as exc:
            error = exc.detail
    return {**serialize(row, "id", "kind", "pricing_version", "expires_at"),
            "ceiling_usd": None if enforced else dollars(row.ceiling),
            "credits_required": credits, "credits_enforced": enforced,
            "executions": sum(bool(line["ceiling"]) for line in row.lines),
            "cached": sum(bool(line.get("cached_response_id")) for line in row.lines),
            "providers": sorted(providers), "ready": error is None, "reason": error}


def period_total(db, since, *filters):
    charge = case((Usage.status == "released", 0),
                  (Usage.actual.is_not(None), Usage.actual), else_=Usage.ceiling)
    return int(db.scalar(select(func.coalesce(func.sum(charge), 0)).where(
        or_(func.coalesce(Usage.request_at, Usage.created_at) >= since, Usage.status.in_(OUTSTANDING)),
        Usage.status.in_(CHARGEABLE), *filters)))


def ensure_budget(db, project, org, user_id, ceiling=0, requested=0):
    config = flags(db)
    today = now().replace(hour=0, minute=0, second=0, microsecond=0)
    month = today.replace(day=1)
    limits = [
        (today, micro(config["daily_limit_usd"]), (), "Global daily budget"),
        (month, micro(config["monthly_limit_usd"]), (), "Global monthly budget"),
        (month, org.monthly_limit, (Usage.org_id == org.id,), "Workspace monthly budget"),
        (month, project.monthly_limit, (Usage.project_id == project.id,), "Project monthly budget"),
    ]
    for since, limit, filters, label in limits:
        if limit is not None and period_total(db, since, *filters) + ceiling > limit:
            raise HTTPException(409, f"{label} has insufficient remaining funds.")
    public_identity = db.get(ApplicationSetting, "public_checker_identity")
    if public_identity and org.id == public_identity.value.get("org_id"):
        public_limit = micro(get_settings().public_checker_daily_api_spend_usd)
        if period_total(db, today, Usage.org_id == org.id) + ceiling > public_limit:
            raise HTTPException(409, "The public checker has reached its daily collection budget.")
    period_rows = select(func.count()).select_from(Usage).where(
        or_(func.coalesce(Usage.request_at, Usage.created_at) >= month, Usage.status.in_(OUTSTANDING)),
        Usage.status.in_(CHARGEABLE))
    if db.scalar(period_rows.where(Usage.org_id == org.id)) + requested > org.monthly_execution_limit:
        raise HTTPException(409, "The workspace has reached its monthly execution allowance.")
    user = db.get(User, user_id, populate_existing=True)
    if not user or user.suspended:
        raise HTTPException(403, "The approving account is unavailable.")
    allowance = user.monthly_execution_limit
    if allowance is not None and db.scalar(period_rows.where(Usage.user_id == user_id)) + requested > allowance:
        raise HTTPException(409, "The user has reached their monthly execution allowance.")


def reserve(db, project, org, user_id, estimate_row, kind=None, request=None, already_locked=False):
    if not already_locked:
        lock_budgets(db)
    db.refresh(org)
    db.refresh(project)
    if org.suspended or project.archived:
        raise HTTPException(403, "This project is unavailable.")
    lines = estimate_row.lines
    managed = get_settings().enforce_customer_credits and (kind or estimate_row.kind) != "public_visibility"
    if managed:
        sync_due(db, org.id)
        if any(line["ceiling"] and "credits" not in line for line in lines):
            raise HTTPException(409, "Generate a new estimate to approve the current credit requirement.")
    plan = active_plan(db, org.id)
    for line in lines:
        if line.get("platform") and (line["platform"] not in org.platform_access or line["platform"] not in project.platforms
                                     or (plan is not None and line["platform"] not in plan.platforms)):
            raise HTTPException(409, "Platform access changed. Generate a new estimate.")
    paid = [line for line in lines if line["ceiling"]]
    for provider in {line["provider"] for line in paid}:
        check_provider(db, provider)
    ceiling = estimate_row.ceiling
    if paid:
        ensure_budget(db, project, org, user_id, ceiling, len(paid))
        if any(line.get("prompt_id") and not db.scalar(select(Prompt.id).where(Prompt.id == line["prompt_id"],
                        Prompt.project_id == project.id, Prompt.approved.is_(True), Prompt.active.is_(True),
                        Prompt.archived.is_(False), Prompt.text == line["text"])) for line in paid):
            raise HTTPException(409, "An approved prompt changed. Generate a new estimate.")
    job = Job(project_id=project.id, user_id=user_id, estimate_id=estimate_row.id, kind=kind or estimate_row.kind,
              request={**(request or {}), "lines": lines})
    db.add(job)
    db.flush()
    rows = [Usage(job_id=job.id, project_id=project.id, org_id=org.id, user_id=user_id, line_number=i,
                  provider=line["provider"], endpoint=line["endpoint"], ceiling=line["ceiling"])
            for i, line in enumerate(lines) if line["ceiling"]]
    db.add_all(rows)
    if managed and rows:
        db.flush()
        reserve_credits(db, job, rows, lines)
    if not paid:
        job.status, job.progress = "complete", 100
        job.result = {"cached_response_ids": [line["cached_response_id"] for line in lines if line.get("cached_response_id")]}
    audit(db, "analysis.approved", user_id, org.id, job.id, ceiling_usd=dollars(ceiling), kind=job.kind)
    return job


def approve(db, project, org, user_id, estimate_id):
    lock_budgets(db)
    row = db.get(Estimate, estimate_id)
    if not row or row.project_id != project.id or row.user_id != user_id:
        raise HTTPException(404, "This estimate does not exist.")
    previous = db.scalar(select(Job).where(Job.estimate_id == row.id))
    if previous:
        return previous
    if row.expires_at <= now():
        raise HTTPException(409, "This estimate expired. Generate a fresh estimate.")
    signature = hashlib.sha256(json.dumps(row.lines, sort_keys=True).encode()).hexdigest()
    active = db.scalars(select(Job).where(Job.project_id == project.id, Job.kind == row.kind,
                         Job.status.in_(("queued", "running", "waiting"))))
    if any(job.request.get("signature") == signature for job in active):
        raise HTTPException(409, "An equivalent analysis is already in progress.")
    return reserve(db, project, org, user_id, row, request={"signature": signature}, already_locked=True)
