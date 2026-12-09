from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import INQUIRY_KINDS, LEAD_STATUSES, AdminUser, AuditLog, Inquiry, InquiryNote
from ..schemas import NoteIn, StatusUpdate
from ..security import current_admin

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


def _filtered(q: str | None, status: str | None, kind: str | None):
    stmt = select(Inquiry)
    if q:
        like = f"%{q.strip()[:100]}%"
        stmt = stmt.where(or_(Inquiry.reference.ilike(like), Inquiry.name.ilike(like), Inquiry.email.ilike(like),
                              Inquiry.company.ilike(like), Inquiry.solution.ilike(like), Inquiry.message.ilike(like)))
    if status:
        if status not in LEAD_STATUSES:
            raise HTTPException(422, "Unknown status.")
        stmt = stmt.where(Inquiry.status == status)
    if kind:
        if kind not in INQUIRY_KINDS:
            raise HTTPException(422, "Unknown type.")
        stmt = stmt.where(Inquiry.kind == kind)
    return stmt


def _row(i: Inquiry) -> dict:
    return {"reference": i.reference, "kind": i.kind, "status": i.status, "name": i.name, "email": i.email,
            "company": i.company, "country": i.country, "solution": i.solution, "created_at": i.created_at.isoformat(),
            "has_mcp": bool(i.mcp and i.mcp.get("mode") not in (None, "none"))}


@router.get("/inquiries")
def list_inquiries(q: str | None = None, status: str | None = None, kind: str | None = None,
                   page: int = Query(1, ge=1, le=10000), size: int = Query(25, ge=5, le=100),
                   db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    stmt = _filtered(q, status, kind)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(Inquiry.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    counts = dict(db.execute(select(Inquiry.status, func.count()).group_by(Inquiry.status)).all())
    return {"total": total, "page": page, "size": size, "items": [_row(r) for r in rows],
            "status_counts": {s: counts.get(s, 0) for s in LEAD_STATUSES}, "statuses": LEAD_STATUSES}


def _get(db: Session, ref: str) -> Inquiry:
    inq = db.scalar(select(Inquiry).where(Inquiry.reference == ref).options(selectinload(Inquiry.notes).selectinload(InquiryNote.author)))
    if not inq:
        raise HTTPException(404, "Inquiry not found.")
    return inq


@router.get("/inquiries/{ref}")
def get_inquiry(ref: str, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    i = _get(db, ref)
    history = db.scalars(select(AuditLog).where(AuditLog.entity == "inquiry", AuditLog.entity_id == ref).order_by(AuditLog.created_at)).all()
    return {**_row(i), "industry": i.industry, "message": i.message, "payload": i.payload, "mcp": i.mcp, "brief_markdown": i.brief_markdown,
            "notes": [{"body": n.body, "author": n.author.email, "created_at": n.created_at.isoformat()} for n in i.notes],
            "history": [{"action": h.action, "detail": h.detail, "created_at": h.created_at.isoformat()} for h in history]}


@router.patch("/inquiries/{ref}")
def update_status(ref: str, body: StatusUpdate, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    i = _get(db, ref)
    if i.status != body.status:
        db.add(AuditLog(actor_id=user.id, action="inquiry.status", entity="inquiry", entity_id=ref,
                        detail={"from": i.status, "to": body.status, "by": user.email}))
        i.status = body.status
        db.commit()
    return {"reference": ref, "status": i.status}


@router.post("/inquiries/{ref}/notes", status_code=201)
def add_note(ref: str, body: NoteIn, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    i = _get(db, ref)
    note = InquiryNote(inquiry_id=i.id, author_id=user.id, body=body.body.strip())
    db.add(note)
    db.add(AuditLog(actor_id=user.id, action="inquiry.note", entity="inquiry", entity_id=ref, detail={"by": user.email}))
    db.commit()
    return {"body": note.body, "author": user.email, "created_at": note.created_at.isoformat()}


@router.get("/inquiries.csv")
def export_csv(q: str | None = None, status: str | None = None, kind: str | None = None,
               db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    rows = db.scalars(_filtered(q, status, kind).order_by(Inquiry.created_at.desc()).limit(5000)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["reference", "created_at", "kind", "status", "name", "email", "company", "country", "solution", "mcp_mode"])
    for r in rows:
        cells = [r.reference, r.created_at.isoformat(), r.kind, r.status, r.name, r.email, r.company or "", r.country or "",
                 r.solution or "", (r.mcp or {}).get("mode", "")]
        # Neutralise spreadsheet formula injection from visitor-supplied text.
        w.writerow(["'" + c if c[:1] in ("=", "+", "-", "@") else c for c in cells])
    db.add(AuditLog(actor_id=user.id, action="inquiry.export", entity="inquiry", entity_id="*", detail={"rows": len(rows)}))
    db.commit()
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="squbeck-inquiries.csv"'})
