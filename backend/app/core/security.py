import hashlib
import hmac
import secrets
import smtplib
from datetime import timedelta
from email.message import EmailMessage
from ipaddress import ip_address
from time import time
from urllib.parse import urlencode

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import database, now, transaction
from app.models import AccountToken, Audit, Membership, Organization, Project, ProjectGrant, RateBucket, User, UserSession

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=32768, parallelism=2)
DUMMY = PASSWORDS.hash(secrets.token_hex(20))
COOKIE = "signalbase_session"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def csrf(value):
    secret = get_settings().auth_secret or value
    return hmac.new(secret.encode(), f"csrf:{value}".encode(), hashlib.sha256).hexdigest()


def check_password(encoded, password):
    try:
        return PASSWORDS.verify(encoded, password)
    except (InvalidHashError, VerificationError):
        return False


def audit(db, action, actor=None, org=None, target=None, **details):
    db.add(Audit(action=action, actor_id=actor, org_id=org, target=target, details=details))


def issue_session(db, response, user_id):
    token = secrets.token_urlsafe(32)
    settings = get_settings()
    hours = settings.session_hours
    db.add(UserSession(user_id=user_id, token_hash=digest(token), expires_at=now() + timedelta(hours=hours)))
    response.set_cookie(COOKIE, token, max_age=hours * 3600, secure=settings.secure_cookies,
                        httponly=True, samesite="lax", path="/")
    return csrf(token)


def session_identity(request: Request, db: Session = Depends(database)):
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Sign in to continue.")
    session = db.scalar(select(UserSession).where(UserSession.token_hash == digest(token), UserSession.expires_at > now()))
    user = db.get(User, session.user_id) if session else None
    if user is None or user.suspended:
        raise HTTPException(401, "Your session has expired.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), csrf(token)):
            raise HTTPException(403, "The session security token is invalid. Reload and try again.")
    return user, session


def current_user(identity=Depends(session_identity)):
    return identity[0]


def admin_user(user=Depends(current_user)):
    if not user.super_admin:
        raise HTTPException(403, "Super administrator access required.")
    return user


def org_access(db, user, org_id, roles=None):
    membership = db.scalar(select(Membership).where(Membership.org_id == org_id, Membership.user_id == user.id))
    org = db.get(Organization, org_id)
    if not membership or org is None:
        raise HTTPException(404, "Organization does not exist.")
    if org.suspended or (roles and membership.role not in roles):
        raise HTTPException(403, "Your role or organization status prevents this action.")
    return org, membership


def project_access(db, user, project_id, write=False, admin=False):
    project = db.get(Project, project_id)
    if project is None or project.archived:
        raise HTTPException(404, "Project does not exist.")
    org, membership = org_access(db, user, project.org_id)
    if membership.role != "admin":
        grant = db.scalar(select(ProjectGrant.id).where(
            ProjectGrant.project_id == project.id, ProjectGrant.membership_id == membership.id
        ))
        if not grant:
            raise HTTPException(404, "Project does not exist.")
        if admin or (write and membership.role == "viewer"):
            raise HTTPException(403, "Your project role prevents this action.")
    return project, org, membership


def rate_limit(key, limit=10, seconds=900):
    # The upsert and increment occur atomically for every API process.
    with transaction() as db:
        table = RateBucket.__table__
        insert = sqlite_insert if db.bind.dialect.name == "sqlite" else postgres_insert
        query = insert(table).values(key=digest(key), bucket=int(time()) // seconds, count=1,
                                     expires_at=now() + timedelta(seconds=seconds))
        query = query.on_conflict_do_update(index_elements=[table.c.key, table.c.bucket],
                                            set_={"count": table.c.count + 1}).returning(table.c.count)
        used = db.scalar(query)
    if used > limit:
        raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": str(seconds)})


def client_ip(request):
    if get_settings().trust_render_client_ip:
        # Render's public ingress sets this header before Next.js proxies the request.
        client = request.headers.get("cf-connecting-ip")
        if client:
            try:
                return str(ip_address(client))
            except ValueError:
                pass
    return request.client.host if request.client else "unknown"


def account_token(db, user_id, purpose):
    db.execute(delete(AccountToken).where(AccountToken.user_id == user_id, AccountToken.purpose == purpose))
    token = secrets.token_urlsafe(32)
    db.add(AccountToken(user_id=user_id, token_hash=digest(token), purpose=purpose,
                        expires_at=now() + timedelta(hours=1 if purpose == "reset" else 24)))
    return token


def mail_link(email, subject, route, token):
    settings = get_settings()
    if not settings.smtp_host:
        return
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.smtp_from_email
    message["To"] = email
    message.set_content(f"{subject}\n\n{settings.frontend_url.rstrip('/')}/{route}?{urlencode({'token': token})}")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        import logging
        logging.getLogger(__name__).warning("Account email delivery failed", extra={"email_subject": subject})
