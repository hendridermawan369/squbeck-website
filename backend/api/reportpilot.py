"""ReportPilot demo API (Phase 4): generate a frozen monthly snapshot, approve it, download PDF/Excel."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ReportRun
from ..modules.reportpilot import compute, render
from ..security import same_origin
from .databridge import _ready, demo_session

router = APIRouter(prefix="/api/v1/reportpilot", tags=["reportpilot"])
PER_HOUR = 30


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    period: str = Field(pattern=r"^\d{4}-\d{2}$")


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=2, max_length=80)


def _out(r: ReportRun) -> dict:
    return {"id": r.id, "source": r.source, "period": r.period, "version": r.version, "status": r.status, "narrative": r.narrative,
            "reviewer": r.reviewer, "approved_at": r.approved_at.isoformat() if r.approved_at else None, "created_at": r.created_at.isoformat(),
            "title": r.snapshot.get("title"), "kpis": r.snapshot.get("kpis", []), "trend": r.snapshot.get("trend", [])}


def _get(db: Session, key: str, rid: int) -> ReportRun:
    r = db.get(ReportRun, rid)
    if not r or r.session_key != key:
        raise HTTPException(404, "Report not found in this browser session.")
    return r


@router.get("/periods")
def periods():
    return {"sources": compute.SOURCES, "periods": compute.available_periods()}


@router.post("/reports", status_code=201)
def create(body: CreateIn, request: Request, response: Response, db: Session = Depends(get_db), _=Depends(same_origin)):
    _ready()
    key = demo_session(request, response)
    if body.source not in compute.SOURCES or body.period not in compute.available_periods():
        raise HTTPException(422, "Choose a source and one of the available periods.")
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    if db.scalar(select(func.count()).select_from(ReportRun).where(ReportRun.session_key == key, ReportRun.created_at >= since)) >= PER_HOUR:
        raise HTTPException(429, "Report limit reached for this hour.")
    version = 1 + (db.scalar(select(func.max(ReportRun.version)).where(ReportRun.session_key == key, ReportRun.source == body.source,
                                                                      ReportRun.period == body.period)) or 0)
    snap = compute.build(body.source, body.period)
    run = ReportRun(session_key=key, source=body.source, period=body.period, version=version, snapshot=snap, narrative=compute.narrative(snap))
    db.add(run)
    db.commit()
    return _out(run)


@router.get("/reports")
def list_reports(request: Request, response: Response, source: str | None = None, db: Session = Depends(get_db)):
    _ready()
    key = demo_session(request, response)
    q = select(ReportRun).where(ReportRun.session_key == key)
    if source:
        q = q.where(ReportRun.source == source)
    return {"reports": [_out(r) for r in db.scalars(q.order_by(ReportRun.created_at.desc()).limit(30)).all()]}


@router.post("/reports/{rid}/approve")
def approve(rid: int, body: ApproveIn, request: Request, response: Response, db: Session = Depends(get_db), _=Depends(same_origin)):
    _ready()
    r = _get(db, demo_session(request, response), rid)
    if r.status == "Approved":
        raise HTTPException(409, "Already approved. Generate a new version to change it.")
    r.status, r.reviewer, r.approved_at = "Approved", re.sub(r"\s+", " ", body.reviewer).strip(), datetime.now(timezone.utc)
    db.commit()
    return _out(r)


@router.get("/reports/{rid}/download")
def download(rid: int, request: Request, response: Response, format: str = Query(pattern="^(pdf|xlsx)$"), db: Session = Depends(get_db)):
    _ready()
    r = _get(db, demo_session(request, response), rid)
    name = f"SQUBECK-{r.source.replace('_', '-')}-{r.period}-v{r.version}{'' if r.status == 'Approved' else '-DRAFT'}"
    if format == "pdf":
        return Response(render.to_pdf(r), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(render.to_xlsx(r), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
