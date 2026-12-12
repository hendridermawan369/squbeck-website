"""Client Portal sessions and roles.

A portal session is a signed cookie (separate name and salt from the admin session) holding the client user id, the
organization id and a CSRF token. ``current_client`` loads the user, checks the organization and subscription, and binds
the database session to the user's organization, so the tenant guard (backend/tenancy.py) filters every later query.
"""
from __future__ import annotations

import hmac
import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import ClientUser, Organization, Subscription
from .modules.saas.core import PORTAL_OPEN, PORTAL_WRITE
from .tenancy import bind_tenant

COOKIE = "sqb_portal"
SESSION_MAX_AGE = 8 * 3600
RANK = {"viewer": 1, "manager": 2, "owner": 3}
_serializer = URLSafeTimedSerializer(settings.secret_key, salt="sqb-portal-session")


@dataclass
class ClientCtx:
    user: ClientUser
    org: Organization
    sub: Subscription | None
    db: Session

    @property
    def can_write(self) -> bool:
        return bool(self.sub and self.sub.status in PORTAL_WRITE)


def issue(user: ClientUser) -> tuple[str, str]:
    csrf = secrets.token_urlsafe(24)
    return _serializer.dumps({"uid": user.id, "org": user.organization_id, "csrf": csrf}), csrf


def read(request: Request) -> dict | None:
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    try:
        return _serializer.loads(raw, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return None


def current_client(request: Request, db: Session = Depends(get_db)) -> ClientCtx:
    data = read(request)
    if not data:
        raise HTTPException(401, "Sign in required.")
    user = db.get(ClientUser, data.get("uid"))
    org = db.get(Organization, data.get("org"))
    if not user or not org or user.organization_id != org.id or not user.is_active or not org.is_active or org.kind != "client":
        raise HTTPException(401, "Sign in required.")
    sub = db.scalar(select(Subscription).where(Subscription.organization_id == org.id))
    if not sub or sub.status not in PORTAL_OPEN:
        raise HTTPException(403, "This workspace is not active. Contact SQUBECK to reactivate it.")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and not hmac.compare_digest(request.headers.get("x-csrf-token", ""), data.get("csrf", "")):
        raise HTTPException(403, "Invalid or missing CSRF token.")
    request.state.csrf = data.get("csrf")
    bind_tenant(db, org.id)
    return ClientCtx(user=user, org=org, sub=sub, db=db)


def role(minimum: str, write: bool = False):
    def dep(ctx: ClientCtx = Depends(current_client)) -> ClientCtx:
        if RANK[ctx.user.role] < RANK[minimum]:
            raise HTTPException(403, f"This needs the {minimum} role.")
        if write and not ctx.can_write:
            raise HTTPException(403, "The workspace is read-only while the subscription is suspended.")
        return ctx
    return dep
