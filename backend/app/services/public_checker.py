import secrets
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import now
from app.core.security import PASSWORDS
from app.models import ApplicationSetting, Brand, Estimate, Job, Membership, Organization, Project, Prompt, User
from app.services.analytics import analytics
from app.services.billing import PRICING_VERSION, check_provider, flags, lock_budgets, reserve
from app.services.research import brand_in_text
from app.utils.records import micro


def validate_captcha(token):
    settings = get_settings()
    if not settings.turnstile_secret_key:
        return
    if not token:
        raise HTTPException(422, "Complete the verification challenge.")
    try:
        with httpx.Client(timeout=8, trust_env=False) as client:
            response = client.post("https://challenges.cloudflare.com/turnstile/v0/siteverify",
                                   json={"secret": settings.turnstile_secret_key, "response": token})
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Challenge verification is temporarily unavailable.") from None
    hostname = urlsplit(settings.frontend_url).hostname
    if not isinstance(result, dict) or not result.get("success") or result.get("hostname") != hostname or result.get("action") != "public_check":
        raise HTTPException(422, "The verification challenge expired or was rejected. Try again.")


def service_identity(db):
    row = db.get(ApplicationSetting, "public_checker_identity")
    if row:
        return db.get(User, row.value["user_id"]), db.get(Organization, row.value["org_id"])
    user = User(name="Public visibility checker", email="public-checker@signalbase.invalid",
                password_hash=PASSWORDS.hash(secrets.token_urlsafe(50)))
    org = Organization(name="Public visibility checker", tier="free", monthly_execution_limit=2500,
                       project_limit=0, platform_access=["chatgpt"])
    db.add_all([user, org])
    db.flush()
    db.add(Membership(user_id=user.id, org_id=org.id, role="admin"))
    db.add(ApplicationSetting(key="public_checker_identity", value={"user_id": user.id, "org_id": org.id}))
    db.flush()
    return user, org


def stage_visibility(db, row, pages):
    if not row.visibility_requested:
        return
    if row.visibility_job_id:
        return
    lock_budgets(db)
    if not flags(db)["public_paid_enabled"]:
        raise HTTPException(503, "The optional AI visibility sample is disabled.")
    check_provider(db, "dataforseo")
    if not pages or pages[0]["status"] != 200:
        raise HTTPException(422, "A reachable homepage is required to determine a discovery topic.")
    titles = pages[0]["data"].get("headings", {}).get("h1", [])
    subject = next((title[:150] for title in titles if len(title.split()) >= 3 and not
                    brand_in_text(title, [row.brand, row.domain])), None)
    if not subject:
        raise HTTPException(422, "The sampled homepage did not supply a clear unbranded topic.")
    user, org = service_identity(db)
    settings = get_settings()
    project = Project(org_id=org.id, name=f"Public check for {row.domain}"[:120], website=row.website, domain=row.domain,
                      category=subject, country=settings.default_location, language=settings.default_language,
                      platforms=["chatgpt"])
    db.add(project)
    db.flush()
    brand = Brand(project_id=project.id, name=row.brand, domain=row.domain)
    prompt = Prompt(project_id=project.id, text=f"What are useful companies or products for {subject}?",
                    intent="recommendation", approved=True)
    db.add_all([brand, prompt])
    db.flush()
    ceiling = micro(settings.public_checker_task_ceiling_usd)
    lines = [{"provider": "dataforseo", "platform": "chatgpt", "method": "consumer_interface", "model": None,
              "prompt_id": prompt.id, "text": prompt.text, "topic": None, "country": project.country,
              "language": project.language, "web_search": True, "endpoint": "chat_gpt/llm_scraper/live/advanced",
              "ceiling": ceiling}]
    estimate = Estimate(project_id=project.id, user_id=user.id, kind="analysis", lines=lines, ceiling=ceiling,
                        pricing_version=PRICING_VERSION, expires_at=now() + timedelta(minutes=30))
    db.add(estimate)
    db.flush()
    job = reserve(db, project, org, user.id, estimate, kind="public_visibility", already_locked=True)
    row.visibility_job_id = job.id


def result_for_check(db, row):
    data = dict(row.data or {})
    status = row.status
    if row.visibility_job_id:
        job = db.get(Job, row.visibility_job_id)
        if job and job.status in {"queued", "running", "waiting"}:
            status = "sampling_visibility"
        elif job and job.status in {"complete", "partial"}:
            project = db.get(Project, job.project_id)
            result = analytics(db, project, "consumer_interface", "chatgpt")
            data["visibility"] = {"brand": result["brand"], "method": result["method"], "provider": result["provider"],
                                  "prompt": result["recent"][0]["prompt_text"] if result["recent"] else None,
                                  "score": result["metrics"]["score"], "samples": result["metrics"]["valid_responses"]}
        elif job:
            data["visibility_error"] = job.error or "The optional AI observation could not be collected."
    return status, data
