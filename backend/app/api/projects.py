import csv
import io
import secrets
from base64 import b64decode, b64encode
from binascii import Error as InvalidBase64
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings
from app.core.database import database, now
from app.core.security import audit, current_user, digest, mail_link, org_access, project_access
from app.crawlers.urls import site_host, validated_website
from app.models import (Brand, BrandAlias, Competitor, Crawl, Invitation, Membership, Organization,
                        Page, Project, ProjectGrant, Prompt, Topic, User)
from app.schemas import CompetitorInput, Grant, NameInput, OrganizationBranding, ProjectInput, PromptImport, PromptInput, RoleInput, TeamInvite
from app.schemas.commerce import BulkPrompts
from app.services.research import save_suggestions, suggest_prompts
from app.services.credits import active_plan
from app.utils.records import dollars, require, serialize

router = APIRouter(tags=["Workspaces and projects"])
ADMIN = {"admin"}


def org_data(org, role=None):
    return {**serialize(org, "id", "name", "tier", "suspended", "project_limit", "monthly_execution_limit",
                        "platform_access"), "role": role, "monthly_limit_usd": dollars(org.monthly_limit),
            "has_logo": bool(org.logo_url)}


def project_data(db, row):
    brand = db.scalar(select(Brand).where(Brand.project_id == row.id))
    aliases = list(db.scalars(select(BrandAlias.name).where(BrandAlias.brand_id == brand.id)))
    return {**serialize(row, "id", "org_id", "name", "website", "domain", "industry", "category", "audience",
                        "products", "country", "language", "platforms", "created_at"),
            "brand": brand.name, "brand_id": brand.id, "aliases": aliases, "monthly_limit_usd": dollars(row.monthly_limit)}


def prompt_data(row):
    return serialize(row, "id", "topic_id", "text", "intent", "tags", "group_name", "branded", "approved", "active", "created_at")


@router.get("/organizations")
def organizations(user=Depends(current_user), db: Session = Depends(database)):
    rows = db.execute(select(Organization, Membership.role).join(Membership, Membership.org_id == Organization.id)
                      .where(Membership.user_id == user.id).order_by(Organization.name))
    return [org_data(org, role) for org, role in rows]


@router.post("/organizations", status_code=201)
def create_org(body: NameInput, user=Depends(current_user), db: Session = Depends(database)):
    org = Organization(name=body.name)
    db.add(org)
    db.flush()
    db.add(Membership(org_id=org.id, user_id=user.id, role="admin"))
    audit(db, "organization.created", user.id, org.id, org.id)
    return org_data(org, "admin")


@router.patch("/organizations/{org_id}")
def update_org(org_id: str, body: NameInput, user=Depends(current_user), db: Session = Depends(database)):
    org, _ = org_access(db, user, org_id, ADMIN)
    org.name = body.name
    audit(db, "organization.updated", user.id, org.id, org.id)
    return org_data(org, "admin")


@router.put("/organizations/{org_id}/branding")
def organization_branding(org_id: str, body: OrganizationBranding, user=Depends(current_user), db: Session = Depends(database)):
    org, _ = org_access(db, user, org_id, ADMIN)
    logo = None
    if body.logo:
        try:
            with Image.open(io.BytesIO(b64decode(body.logo, validate=True))) as image:
                if image.format not in {"PNG", "JPEG"} or max(image.size) > 1600:
                    raise ValueError
                image.thumbnail((360, 120))
                png = io.BytesIO()
                image.convert("RGBA").save(png, format="PNG", optimize=True)
                logo = b64encode(png.getvalue()).decode("ascii")
        except (InvalidBase64, UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
            raise HTTPException(422, "Choose a PNG or JPEG image up to 1,600 pixels wide or high.") from None
    org.logo_url = logo
    audit(db, "organization.branding_changed", user.id, org.id, org.id, logo=bool(logo))
    return {"has_logo": bool(logo)}


@router.get("/organizations/{org_id}/members")
def members(org_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id)
    rows = db.execute(select(Membership, User).join(User, Membership.user_id == User.id).where(Membership.org_id == org_id))
    return [{"id": member.id, "name": account.name, "email": account.email, "role": member.role,
             "projects": list(db.scalars(select(ProjectGrant.project_id).where(ProjectGrant.membership_id == member.id)))}
            for member, account in rows]


@router.get("/organizations/{org_id}/invitations")
def pending_invitations(org_id: str, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id, ADMIN)
    rows = db.scalars(select(Invitation).where(Invitation.org_id == org_id, Invitation.expires_at > now())
                      .order_by(Invitation.created_at.desc(), Invitation.id).limit(100))
    return [serialize(row, "id", "email", "role", "project_ids", "expires_at") for row in rows]


def lock_team_workspace(db, org_id, user):
    db.scalar(select(Organization.id).where(Organization.id == org_id).with_for_update())
    org_access(db, user, org_id, ADMIN)


def validate_project_grants(db, org_id, project_ids):
    ids = set(project_ids)
    valid = set(db.scalars(select(Project.id).where(Project.id.in_(ids), Project.org_id == org_id, Project.archived.is_(False))))
    if valid != ids:
        raise HTTPException(422, "Every project grant must belong to this workspace and be active.")
    return sorted(ids)


@router.post("/organizations/{org_id}/invitations", status_code=201)
def invite(org_id: str, body: TeamInvite, tasks: BackgroundTasks, user=Depends(current_user), db: Session = Depends(database)):
    lock_team_workspace(db, org_id, user)
    email = str(body.email).lower()
    existing_member = db.scalar(select(Membership.id).join(User, Membership.user_id == User.id)
                                .where(Membership.org_id == org_id, User.email == email))
    if existing_member:
        raise HTTPException(409, "This person is already on the team. Manage their access from Workspace members.")
    if body.role == "admin" and body.project_ids:
        raise HTTPException(422, "Workspace admins already have access to all projects.")
    project_ids = validate_project_grants(db, org_id, body.project_ids) if body.project_ids else []
    db.execute(delete(Invitation).where(Invitation.org_id == org_id, Invitation.email == email))
    token = secrets.token_urlsafe(32)
    db.add(Invitation(org_id=org_id, email=email, role=body.role, token_hash=digest(token),
                      project_ids=project_ids, expires_at=now() + timedelta(days=7)))
    audit(db, "team.invitation_created", user.id, org_id, email, role=body.role, projects=project_ids)
    settings = get_settings()
    tasks.add_task(mail_link, email, "You were invited to Signalbase", "invite", token)
    db.commit()
    return {"accept_url": f"{settings.frontend_url.rstrip('/')}/invite?token={token}", "smtp_configured": bool(settings.smtp_host)}


@router.delete("/organizations/{org_id}/invitations/{invitation_id}")
def revoke_invitation(org_id: str, invitation_id: str, user=Depends(current_user), db: Session = Depends(database)):
    lock_team_workspace(db, org_id, user)
    row = require(db.scalar(select(Invitation).where(Invitation.id == invitation_id, Invitation.org_id == org_id)),
                  "Invitation not found.")
    db.delete(row)
    audit(db, "team.invitation_revoked", user.id, org_id, invitation_id)
    return {"ok": True}


def member_for_change(db, org_id, member_id, user):
    lock_team_workspace(db, org_id, user)
    member = require(db.scalar(select(Membership).where(Membership.id == member_id, Membership.org_id == org_id)))
    return member


def protect_last_admin(db, member):
    if member.role == "admin":
        count = db.scalar(select(func.count()).select_from(Membership).where(
            Membership.org_id == member.org_id, Membership.role == "admin"))
        if count <= 1:
            raise HTTPException(409, "At least one workspace admin is required.")


@router.patch("/organizations/{org_id}/members/{member_id}")
def update_member(org_id: str, member_id: str, body: RoleInput, user=Depends(current_user), db: Session = Depends(database)):
    member = member_for_change(db, org_id, member_id, user)
    if body.role != member.role:
        protect_last_admin(db, member)
        member.role = body.role
    audit(db, "team.role_changed", user.id, org_id, member_id, role=body.role)
    return {"ok": True}


@router.delete("/organizations/{org_id}/members/{member_id}")
def remove_member(org_id: str, member_id: str, user=Depends(current_user), db: Session = Depends(database)):
    member = member_for_change(db, org_id, member_id, user)
    protect_last_admin(db, member)
    db.delete(member)
    audit(db, "team.member_removed", user.id, org_id, member_id)
    return {"ok": True}


@router.put("/organizations/{org_id}/members/{member_id}/projects")
def grant_projects(org_id: str, member_id: str, body: Grant, user=Depends(current_user), db: Session = Depends(database)):
    member_for_change(db, org_id, member_id, user)
    ids = validate_project_grants(db, org_id, body.project_ids)
    db.execute(delete(ProjectGrant).where(ProjectGrant.membership_id == member_id))
    db.add_all([ProjectGrant(project_id=project_id, membership_id=member_id) for project_id in ids])
    audit(db, "team.project_access_changed", user.id, org_id, member_id, projects=ids)
    return {"ok": True}


@router.get("/projects")
def projects(org_id: str | None = None, user=Depends(current_user), db: Session = Depends(database)):
    grant = select(ProjectGrant.id).where(ProjectGrant.project_id == Project.id,
                                         ProjectGrant.membership_id == Membership.id).exists()
    statement = (select(Project).join(Membership, Project.org_id == Membership.org_id)
                 .join(Organization, Project.org_id == Organization.id)
                 .where(Membership.user_id == user.id, Organization.suspended.is_(False), Project.archived.is_(False),
                        or_(Membership.role == "admin", grant)).order_by(Project.created_at.desc()))
    if org_id:
        org_access(db, user, org_id)
        statement = statement.where(Project.org_id == org_id)
    return [project_data(db, row) for row in db.scalars(statement)]


def write_project(db, row, body, org):
    website = validated_website(body.website)
    plan = active_plan(db, org.id)
    if not set(body.platforms).issubset(org.platform_access) or (plan and not set(body.platforms).issubset(plan.platforms)):
        raise HTTPException(422, "The workspace tier does not allow one or more of these platforms.")
    row.website, row.domain = website, site_host(website)
    for key in ("name", "industry", "category", "audience", "products", "country", "language", "platforms"):
        setattr(row, key, getattr(body, key))
    row.platforms = list(dict.fromkeys(body.platforms))
    db.add(row)
    db.flush()
    brand = db.scalar(select(Brand).where(Brand.project_id == row.id))
    if brand is None:
        brand = Brand(project_id=row.id, name=body.brand, domain=row.domain)
        db.add(brand)
        db.flush()
    else:
        brand.name, brand.domain = body.brand, row.domain
    db.execute(delete(BrandAlias).where(BrandAlias.brand_id == brand.id))
    db.add_all([BrandAlias(brand_id=brand.id, name=value) for value in dict.fromkeys(body.aliases)])
    db.flush()
    return project_data(db, row)


@router.post("/organizations/{org_id}/projects", status_code=201)
def create_project(org_id: str, body: ProjectInput, user=Depends(current_user), db: Session = Depends(database)):
    org_access(db, user, org_id, ADMIN)
    org = db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    count = db.scalar(select(func.count()).select_from(Project).where(Project.org_id == org_id, Project.archived.is_(False)))
    plan = active_plan(db, org.id)
    if count >= (plan.project_limit if plan else org.project_limit):
        raise HTTPException(409, "The workspace has reached its project allowance.")
    row = Project(org_id=org_id)
    result = write_project(db, row, body, org)
    audit(db, "project.created", user.id, org_id, row.id)
    return result


@router.get("/projects/{project_id}")
def project(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    row, _, member = project_access(db, user, project_id)
    return {**project_data(db, row), "role": member.role}


@router.patch("/projects/{project_id}")
def update_project(project_id: str, body: ProjectInput, user=Depends(current_user), db: Session = Depends(database)):
    row, org, _ = project_access(db, user, project_id, write=True)
    result = write_project(db, row, body, org)
    audit(db, "project.updated", user.id, row.org_id, row.id)
    return result


@router.delete("/projects/{project_id}")
def archive_project(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    row, org, _ = project_access(db, user, project_id, admin=True)
    row.archived = True
    audit(db, "project.archived", user.id, org.id, row.id)
    return {"ok": True}


@router.get("/brands/{project_id}")
def brands(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    row, _, _ = project_access(db, user, project_id)
    data = project_data(db, row)
    return {key: data[key] for key in ("brand", "brand_id", "aliases", "domain")}


@router.get("/prompts/{project_id}")
def prompts(project_id: str, search: str = "", intent: str = "", status: str = "", topic_id: str = "",
            offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=1000),
            user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    query = select(Prompt).where(Prompt.project_id == project_id, Prompt.archived.is_(False))
    if search:
        query = query.where(Prompt.text.icontains(search[:200], autoescape=True))
    if intent:
        query = query.where(Prompt.intent == intent)
    if status in {"approved", "draft", "paused"}:
        query = query.where({"approved": Prompt.approved.is_(True), "draft": Prompt.approved.is_(False),
                             "paused": Prompt.active.is_(False)}[status])
    if topic_id:
        query = query.where(Prompt.topic_id == topic_id)
    return [prompt_data(row) for row in db.scalars(query.order_by(Prompt.created_at.desc()).offset(offset).limit(limit))]


def prompt_record(db, project_id, prompt_id):
    return require(db.scalar(select(Prompt).where(Prompt.id == prompt_id, Prompt.project_id == project_id,
                                                  Prompt.archived.is_(False))), "Prompt does not exist.")


@router.get("/prompts/{project_id}/{prompt_id}")
def prompt_detail(project_id: str, prompt_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return prompt_data(prompt_record(db, project_id, prompt_id))


@router.post("/prompts/{project_id}/bulk")
def change_prompts(project_id: str, body: BulkPrompts, user=Depends(current_user), db: Session = Depends(database)):
    project, org, _ = project_access(db, user, project_id, write=True)
    ids = set(body.ids)
    rows = list(db.scalars(select(Prompt).where(Prompt.project_id == project.id, Prompt.id.in_(ids),
                                                Prompt.archived.is_(False)).with_for_update()))
    if len(rows) != len(ids):
        raise HTTPException(404, "One or more selected prompts are unavailable in this project.")
    field, value = {"approve": ("approved", True), "pause": ("active", False),
                    "resume": ("active", True), "archive": ("archived", True)}[body.action]
    for row in rows:
        setattr(row, field, value)
    audit(db, "prompt.bulk_updated", user.id, org.id, project.id, operation=body.action, count=len(rows))
    return {"updated": len(rows)}


def prompt_capacity(db, project_id):
    db.scalar(select(Project.id).where(Project.id == project_id).with_for_update())
    count = db.scalar(select(func.count()).select_from(Prompt).where(Prompt.project_id == project_id, Prompt.archived.is_(False)))
    return max(0, get_settings().max_prompts_per_project - count)


def prompt_values(db, project_id, body):
    values = body.model_dump()
    values["text"] = body.text.strip()
    if len(values["text"]) < 3:
        raise HTTPException(422, "Prompt text requires at least three characters.")
    if body.topic_id and not db.scalar(select(Topic.id).where(Topic.id == body.topic_id, Topic.project_id == project_id)):
        raise HTTPException(422, "The topic does not belong to this project.")
    return values


@router.post("/prompts/{project_id}", status_code=201)
def add_prompt(project_id: str, body: PromptInput, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    if prompt_capacity(db, project_id) < 1:
        raise HTTPException(409, "This project reached its prompt allowance.")
    row = Prompt(project_id=project_id, **prompt_values(db, project_id, body))
    db.add(row)
    db.flush()
    return prompt_data(row)


@router.put("/prompts/{project_id}/{prompt_id}")
def edit_prompt(project_id: str, prompt_id: str, body: PromptInput, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = prompt_record(db, project_id, prompt_id)
    for key, value in prompt_values(db, project_id, body).items():
        setattr(row, key, value)
    return prompt_data(row)


@router.post("/prompts/{project_id}/{prompt_id}/duplicate")
def duplicate_prompt(project_id: str, prompt_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    if prompt_capacity(db, project_id) < 1:
        raise HTTPException(409, "This project reached its prompt allowance.")
    source = prompt_record(db, project_id, prompt_id)
    data = serialize(source, "topic_id", "text", "intent", "tags", "group_name", "branded", "active")
    row = Prompt(project_id=project_id, approved=False, **data)
    db.add(row)
    db.flush()
    return prompt_data(row)


@router.delete("/prompts/{project_id}/{prompt_id}")
def delete_prompt(project_id: str, prompt_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = prompt_record(db, project_id, prompt_id)
    row.archived = True
    return {"ok": True}


@router.post("/prompts/{project_id}/import")
def import_prompts(project_id: str, body: PromptImport, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    capacity = prompt_capacity(db, project_id)
    try:
        reader = csv.DictReader(io.StringIO(body.csv.removeprefix("\ufeff")))
        if not reader.fieldnames or "text" not in reader.fieldnames:
            raise HTTPException(422, "The CSV needs a text column.")
        data = [prompt_values(db, project_id, PromptInput(text=row["text"] or "",
                    intent=row.get("intent") or "informational", group_name=row.get("group") or "",
                    tags=[item.strip() for item in (row.get("tags") or "").split("|") if item.strip()],
                    branded=(row.get("branded") or "").lower() == "true")) for row in reader]
    except ValueError:
        raise HTTPException(422, "Check CSV values and the prompt length or intent.") from None
    if len(data) > capacity:
        raise HTTPException(409, f"The project can accept {capacity} more prompts.")
    db.add_all([Prompt(project_id=project_id, **value) for value in data])
    return {"imported": len(data)}


@router.post("/prompts/{project_id}/suggest")
def generate_prompts(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project, _, _ = project_access(db, user, project_id, write=True)
    prompt_capacity(db, project_id)
    brand = db.scalar(select(Brand).where(Brand.project_id == project_id))
    page = db.scalar(select(Page).join(Crawl, Page.crawl_id == Crawl.id).where(Crawl.project_id == project_id, Page.depth == 0)
                     .order_by(Crawl.created_at.desc()).limit(1))
    if not (project.category or project.industry or project.products or page):
        raise HTTPException(409, "Add a business category or complete a website audit first.")
    return [prompt_data(row) for row in save_suggestions(db, project_id, suggest_prompts(project, brand, page.data if page else None))]


@router.get("/topics/{project_id}")
def topics(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return [serialize(row, "id", "name") for row in db.scalars(select(Topic).where(Topic.project_id == project_id).order_by(Topic.name))]


@router.post("/topics/{project_id}", status_code=201)
def add_topic(project_id: str, body: NameInput, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = Topic(project_id=project_id, name=body.name)
    db.add(row)
    db.flush()
    return serialize(row, "id", "name")


@router.put("/topics/{project_id}/{topic_id}")
def rename_topic(project_id: str, topic_id: str, body: NameInput, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = require(db.scalar(select(Topic).where(Topic.id == topic_id, Topic.project_id == project_id)))
    row.name = body.name
    return serialize(row, "id", "name")


@router.delete("/topics/{project_id}/{topic_id}")
def delete_topic(project_id: str, topic_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = require(db.scalar(select(Topic).where(Topic.id == topic_id, Topic.project_id == project_id)))
    db.delete(row)
    return {"ok": True}


def competitor_data(row):
    return serialize(row, "id", "name", "domain", "aliases", "approved")


@router.get("/competitors/{project_id}")
def competitors(project_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id)
    return [competitor_data(row) for row in db.scalars(select(Competitor).where(Competitor.project_id == project_id)
                                                       .order_by(Competitor.name))]


def competitor_values(body):
    data = body.model_dump()
    data["domain"] = site_host(validated_website(body.domain)) if body.domain.strip() else ""
    return data


@router.post("/competitors/{project_id}", status_code=201)
def add_competitor(project_id: str, body: CompetitorInput, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = Competitor(project_id=project_id, **competitor_values(body))
    db.add(row)
    db.flush()
    return competitor_data(row)


@router.put("/competitors/{project_id}/{competitor_id}")
def edit_competitor(project_id: str, competitor_id: str, body: CompetitorInput, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = require(db.scalar(select(Competitor).where(Competitor.id == competitor_id, Competitor.project_id == project_id)))
    for key, value in competitor_values(body).items():
        setattr(row, key, value)
    return competitor_data(row)


@router.delete("/competitors/{project_id}/{competitor_id}")
def delete_competitor(project_id: str, competitor_id: str, user=Depends(current_user), db: Session = Depends(database)):
    project_access(db, user, project_id, write=True)
    row = require(db.scalar(select(Competitor).where(Competitor.id == competitor_id, Competitor.project_id == project_id)))
    db.delete(row)
    return {"ok": True}
