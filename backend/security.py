"""Password hashing, signed admin sessions, CSRF and request fingerprinting."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import AdminUser

COOKIE = "sqb_admin"
SESSION_MAX_AGE = 8 * 3600
_serializer = URLSafeTimedSerializer(settings.secret_key, salt="sqb-admin-session")

def client_fingerprint(request: Request) -> str:
    """Salted hash of the client IP. The raw IP is never stored."""
    # Only trust proxy headers where the platform sets them (Vercel overwrites x-real-ip /
    # x-forwarded-for). Elsewhere use the socket address so clients cannot spoof their IP.
    ip = request.client.host if request.client else "unknown"
    if os.getenv("VERCEL"):
        ip = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", ip).split(",")[0].strip()
    return hmac.new(settings.secret_key.encode(), ip.encode(), hashlib.sha256).hexdigest()


def issue_session(user_id: int) -> tuple[str, str]:
    csrf = secrets.token_urlsafe(24)
    return _serializer.dumps({"uid": user_id, "csrf": csrf}), csrf


def read_session(request: Request) -> dict | None:
    raw = request.cookies.get(COOKIE)
    if not raw:
        return None
    try:
        return _serializer.loads(raw, max_age=SESSION_MAX_AGE)
    except BadSignature:
        return None


def current_admin(request: Request, db: Session = Depends(get_db)) -> AdminUser:
    data = read_session(request)
    if not data:
        raise HTTPException(401, "Sign in required.")
    user = db.get(AdminUser, data.get("uid"))
    if not user or not user.is_active:
        raise HTTPException(401, "Sign in required.")
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        token = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(token, data.get("csrf", "")):
            raise HTTPException(403, "Invalid or missing CSRF token.")
    request.state.csrf = data.get("csrf")
    return user


def same_origin(request: Request) -> None:
    """Reject cross-site form posts to public write endpoints."""
    origin = request.headers.get("origin")
    if not origin or origin == "null":
        return
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").lower()
    if urlparse(origin).netloc.lower() not in {host, urlparse(settings.site_url).netloc.lower()}:
        raise HTTPException(403, "Cross-origin submission rejected.")
