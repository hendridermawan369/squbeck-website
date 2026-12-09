from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import AdminUser, AuditLog, LoginAttempt
from ..schemas import LoginIn
from ..passwords import verify_password
from ..security import COOKIE, SESSION_MAX_AGE, client_fingerprint, current_admin, issue_session, same_origin

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_DUMMY_HASH = "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


def ensure_bootstrap_admin(db: Session) -> None:
    """Create or update the admin from ADMIN_EMAIL / ADMIN_PASSWORD_HASH env vars."""
    if not (settings.admin_email and settings.admin_password_hash):
        return
    email = settings.admin_email.strip().lower()
    user = db.scalar(select(AdminUser).where(AdminUser.email == email))
    if user is None:
        db.add(AdminUser(email=email, password_hash=settings.admin_password_hash))
        db.commit()
    elif user.password_hash != settings.admin_password_hash:
        user.password_hash = settings.admin_password_hash
        db.commit()


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db), _=Depends(same_origin)):
    ensure_bootstrap_admin(db)
    ip_hash = client_fingerprint(request)
    since = datetime.now(timezone.utc) - timedelta(minutes=15)
    fails = db.scalar(select(func.count()).select_from(LoginAttempt)
                      .where(LoginAttempt.ip_hash == ip_hash, LoginAttempt.success.is_(False), LoginAttempt.created_at >= since))
    if fails >= settings.login_limit_per_15min:
        raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
    email = body.email.strip().lower()
    user = db.scalar(select(AdminUser).where(AdminUser.email == email))
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH) and bool(user and user.is_active)
    db.add(LoginAttempt(email=email[:254], ip_hash=ip_hash, success=ok))
    if not ok:
        db.commit()
        raise HTTPException(401, "Email or password is incorrect.")
    user.last_login_at = datetime.now(timezone.utc)
    db.add(AuditLog(actor_id=user.id, action="auth.login", entity="admin_user", entity_id=str(user.id), detail={}))
    db.commit()
    token, csrf = issue_session(user.id)
    response.set_cookie(COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True, secure=settings.secure_cookies,
                        samesite="strict", path="/")
    return {"email": user.email, "csrf": csrf}


@router.post("/logout")
def logout(response: Response, user: AdminUser = Depends(current_admin)):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request, user: AdminUser = Depends(current_admin)):
    return {"email": user.email, "csrf": request.state.csrf}
