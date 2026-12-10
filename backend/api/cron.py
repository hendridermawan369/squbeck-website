"""Cron entry point. Vercel Cron calls GET with ``Authorization: Bearer $CRON_SECRET``; any other scheduler can do the same."""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import jobs
from ..config import settings
from ..database import get_db

router = APIRouter(prefix="/api/v1/cron", tags=["cron"])


def _authorised(request: Request) -> None:
    if not settings.cron_secret:
        raise HTTPException(503, "CRON_SECRET is not configured, so scheduled jobs are disabled.")
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given, f"Bearer {settings.cron_secret}"):
        raise HTTPException(401, "Not authorised.")


@router.get("/tick")
def tick(request: Request, db: Session = Depends(get_db)):
    _authorised(request)
    return jobs.tick(db)
