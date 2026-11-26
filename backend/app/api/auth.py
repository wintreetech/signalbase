import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import database, now
from app.core.security import (COOKIE, DUMMY, PASSWORDS, account_token, audit, check_password, client_ip,
                               csrf, current_user, digest, issue_session, mail_link, rate_limit, session_identity)
from app.models import AccountToken, Invitation, Membership, Organization, Project, ProjectGrant, User, UserSession
from app.schemas import EmailInput, Login, NameInput, PasswordChange, Register, Reset, TokenInput

router = APIRouter(tags=["Authentication"])


def user_data(user):
    return {"id": user.id, "email": user.email, "name": user.name, "verified": user.verified,
            "super_admin": user.super_admin, "currency": user.currency, "language": user.preference_language,
            "theme": user.theme, "welcome_tour_pending": user.welcome_tour_pending}


@router.post("/auth/register", status_code=201)
def register(body: Register, request: Request, tasks: BackgroundTasks, db: Session = Depends(database)):
    rate_limit(f"register:{client_ip(request)}")
    user = User(email=str(body.email).lower(), name=body.name, password_hash=PASSWORDS.hash(body.password),
                welcome_tour_pending=True)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "This email already has an account.") from None
    if get_settings().smtp_host:
        token = account_token(db, user.id, "verify")
        tasks.add_task(mail_link, user.email, "Verify your Signalbase email", "verify-email", token)
    audit(db, "account.register", actor=user.id)
    db.commit()
    return user_data(user)


@router.post("/auth/login")
def login(body: Login, request: Request, response: Response, db: Session = Depends(database)):
    email = str(body.email).lower()
    rate_limit(f"login:ip:{client_ip(request)}", 25)
    rate_limit(f"login:email:{email}", 10)
    user = db.scalar(select(User).where(User.email == email))
    valid = check_password(user.password_hash if user else DUMMY, body.password)
    if not valid or not user or user.suspended:
        audit(db, "account.login_failed", actor=user.id if user else None)
        db.commit()
        raise HTTPException(401, "Email or password is incorrect.")
    if PASSWORDS.check_needs_rehash(user.password_hash):
        user.password_hash = PASSWORDS.hash(body.password)
    token = issue_session(db, response, user.id)
    audit(db, "account.login", actor=user.id)
    return {**user_data(user), "csrf": token}


@router.get("/auth/me")
def me(request: Request, user=Depends(current_user)):
    return {**user_data(user), "csrf": csrf(request.cookies[COOKIE])}


@router.post("/auth/welcome-tour/dismiss")
def dismiss_welcome_tour(user=Depends(current_user)):
    user.welcome_tour_pending = False
    return {"ok": True}


@router.post("/auth/logout")
def logout(response: Response, identity=Depends(session_identity), db: Session = Depends(database)):
    user, session = identity
    db.delete(session)
    audit(db, "account.logout", actor=user.id)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/sessions")
def sessions(identity=Depends(session_identity), db: Session = Depends(database)):
    user, current = identity
    rows = db.scalars(select(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at > now()))
    return [{"id": row.id, "created_at": row.created_at, "expires_at": row.expires_at,
             "current": row.id == current.id} for row in rows]


@router.delete("/auth/sessions/{session_id}")
def revoke(session_id: str, response: Response, identity=Depends(session_identity), db: Session = Depends(database)):
    user, current = identity
    row = db.get(UserSession, session_id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Session does not exist.")
    db.delete(row)
    if current.id == row.id:
        response.delete_cookie(COOKIE, path="/")
    audit(db, "account.session_revoked", actor=user.id, target=row.id)
    return {"ok": True}


@router.patch("/users/me")
def profile(body: NameInput, user=Depends(current_user), db: Session = Depends(database)):
    user.name = body.name
    db.add(user)
    audit(db, "account.profile_updated", actor=user.id)
    return user_data(user)


@router.post("/auth/change-password")
def change_password(body: PasswordChange, identity=Depends(session_identity), db: Session = Depends(database)):
    user, session = identity
    rate_limit(f"password:{user.id}", 5)
    if not check_password(user.password_hash, body.current_password):
        raise HTTPException(400, "Current password is incorrect.")
    user.password_hash = PASSWORDS.hash(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id, UserSession.id != session.id))
    db.execute(delete(AccountToken).where(AccountToken.user_id == user.id, AccountToken.purpose == "reset"))
    audit(db, "account.password_changed", actor=user.id)
    return {"ok": True}


def send_account_email(email, purpose, tasks, db):
    settings = get_settings()
    if not settings.smtp_host:
        raise HTTPException(503, "Email delivery is unavailable. Contact your workspace operator.")
    user = db.scalar(select(User).where(User.email == email, User.suspended.is_(False)))
    if user and (purpose == "reset" or not user.verified):
        token = account_token(db, user.id, purpose)
        route = "reset-password" if purpose == "reset" else "verify-email"
        tasks.add_task(mail_link, email, "Your Signalbase account link", route, token)
        db.commit()
    return {"ok": True}


@router.post("/auth/forgot-password")
def forgot(body: EmailInput, request: Request, tasks: BackgroundTasks, db: Session = Depends(database)):
    rate_limit(f"forgot:{client_ip(request)}", 5)
    rate_limit(f"forgot:{str(body.email).lower()}", 3)
    return send_account_email(str(body.email).lower(), "reset", tasks, db)


@router.post("/auth/send-verification")
def resend(tasks: BackgroundTasks, user=Depends(current_user), db: Session = Depends(database)):
    rate_limit(f"verify:{user.id}", 3)
    return send_account_email(user.email, "verify", tasks, db)


def take_token(db, token, purpose):
    row = db.scalar(delete(AccountToken).where(AccountToken.token_hash == digest(token),
                                               AccountToken.purpose == purpose,
                                               AccountToken.expires_at > now()).returning(AccountToken.user_id))
    user = db.get(User, row) if row else None
    if not user or user.suspended:
        raise HTTPException(400, "This account link is invalid or expired.")
    return user


@router.post("/auth/reset-password")
def reset(body: Reset, request: Request, db: Session = Depends(database)):
    rate_limit(f"reset:{client_ip(request)}", 10)
    user = take_token(db, body.token, "reset")
    user.password_hash = PASSWORDS.hash(body.password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, "account.password_reset", actor=user.id)
    return {"ok": True}


@router.post("/auth/verify-email")
def verify(body: TokenInput, request: Request, db: Session = Depends(database)):
    rate_limit(f"verify-link:{client_ip(request)}", 10)
    user = take_token(db, body.token, "verify")
    user.verified = True
    audit(db, "account.email_verified", actor=user.id)
    return {"ok": True}


@router.post("/auth/accept-invitation")
def accept_invite(body: TokenInput, user=Depends(current_user), db: Session = Depends(database)):
    token_hash = digest(body.token)
    match = (Invitation.token_hash == token_hash, Invitation.email == user.email)
    org_id = db.scalar(select(Invitation.org_id).where(*match, Invitation.expires_at > now()))
    if not org_id:
        raise HTTPException(400, "This invitation is invalid, expired, or belongs to a different email.")
    org = db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    row = db.scalar(select(Invitation).where(*match, Invitation.org_id == org_id, Invitation.expires_at > now()))
    if not org or not row:
        raise HTTPException(400, "This invitation is invalid, expired, or belongs to a different email.")
    if org.suspended:
        raise HTTPException(403, "This workspace is suspended.")
    existing = db.scalar(select(Membership).where(Membership.org_id == org.id, Membership.user_id == user.id))
    if not existing:
        membership = Membership(org_id=org.id, user_id=user.id, role=row.role)
        db.add(membership)
        db.flush()
        if row.role != "admin" and row.project_ids:
            active_ids = db.scalars(select(Project.id).where(Project.id.in_(row.project_ids),
                                    Project.org_id == org.id, Project.archived.is_(False))).all()
            db.add_all(ProjectGrant(project_id=project_id, membership_id=membership.id) for project_id in active_ids)
    audit(db, "team.invitation_accepted", actor=user.id, org=org.id)
    db.delete(row)
    return {"organization_id": org.id}
