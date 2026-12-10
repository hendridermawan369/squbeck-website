from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from .. import mailer
from ..models import AuditLog, Inquiry, Organization
from ..tenancy import INTERNAL_ORG
from ..schemas import BuilderIn, ContactIn, InquiryCreated
from ..security import client_fingerprint, same_origin
from ..services.brief import builder_markdown, contact_markdown, markdown_to_pdf

router = APIRouter(prefix="/api/v1", tags=["inquiries"])
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to avoid misreading


def new_reference() -> str:
    year = datetime.now(timezone.utc).year
    return f"SQB-{year}-" + "".join(secrets.choice(_ALPHABET) for _ in range(6))


def _check_storage() -> None:
    if not settings.storage_ready:
        raise HTTPException(503, "Inquiry storage is not configured on this deployment, so nothing was saved. Please try again later.")


def _rate_limit(db: Session, ip_hash: str) -> None:
    since = datetime.now(timezone.utc) - timedelta(hours=1)
    count = db.scalar(select(func.count()).select_from(Inquiry).where(Inquiry.ip_hash == ip_hash, Inquiry.created_at >= since))
    if count >= settings.inquiry_limit_per_hour:
        raise HTTPException(429, "Too many submissions from this network in the last hour. Please try again later.")


KIND_LABEL = {"contact": "Contact message", "builder": "Solution brief", "proposal": "Proposal request"}


def staff_recipients(db: Session) -> list[str]:
    org = db.scalar(select(Organization).where(Organization.slug == INTERNAL_ORG))
    found = {*(org.notify_emails if org else []), *settings.notify_to, *([settings.contact_email] if settings.contact_email else [])}
    if not found and settings.admin_email:
        found = {settings.admin_email}  # nobody configured: tell the operator rather than nobody
    return sorted(found)


def _notify(db: Session, inq: Inquiry) -> None:
    """Queue a short internal notification. The visitor is never emailed, so the form cannot be used to send mail to others."""
    text = (inq.message or "").strip()
    body = (f"{KIND_LABEL.get(inq.kind, inq.kind)} {inq.reference}\n\n"
            f"From: {inq.name} <{inq.email}>\nCompany: {inq.company or '-'} ({inq.country or '-'})\nTopic: {inq.solution or '-'}\n\n"
            f"{text[:1200]}{'…' if len(text) > 1200 else ''}\n\nOpen it in the admin inbox: {settings.site_url.rstrip('/')}/admin\n")
    mailer.enqueue(db, to=staff_recipients(db), subject=f"New {KIND_LABEL.get(inq.kind, inq.kind).lower()} {inq.reference}"
                   f" from {inq.company or inq.name}", body=body, kind="inquiry.notify")


def _store(db: Session, request: Request, *, kind, contact, company, country, industry, solution, message, payload, mcp, render, tasks: BackgroundTasks | None = None) -> InquiryCreated:
    ip_hash = client_fingerprint(request)
    _rate_limit(db, ip_hash)
    for _ in range(5):
        ref = new_reference()
        md = render(ref)
        inq = Inquiry(reference=ref, kind=kind, name=contact.name, email=contact.email, company=company, country=country,
                      industry=industry, solution=solution, message=message, payload=payload, mcp=mcp, brief_markdown=md, ip_hash=ip_hash)
        db.add(inq)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            continue
        db.add(AuditLog(action="inquiry.created", entity="inquiry", entity_id=ref, detail={"kind": kind}))
        _notify(db, inq)
        db.commit()
        if tasks is not None:
            tasks.add_task(mailer.deliver_in_background)
        return InquiryCreated(reference=ref, brief_markdown=md, received_at=inq.created_at.isoformat())
    raise HTTPException(500, "Could not allocate a reference number. Please retry.")


@router.post("/inquiries/contact", response_model=InquiryCreated, status_code=201)
def create_contact(body: ContactIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db), _=Depends(same_origin)):
    _check_storage()
    if body.website:
        raise HTTPException(400, "Submission rejected.")
    return _store(db, request, kind="contact", contact=body.contact, company=body.company, country=body.country, industry=None,
                  solution=body.topic, message=body.message, payload=body.model_dump(exclude={"website"}), mcp=None,
                  render=lambda ref: contact_markdown(body, ref), tasks=tasks)


@router.post("/inquiries/project", response_model=InquiryCreated, status_code=201)
def create_project(body: BuilderIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db), _=Depends(same_origin)):
    _check_storage()
    if body.website:
        raise HTTPException(400, "Submission rejected.")
    sel = body.selection
    solution = sel.line or (f"{len(sel.modules)} modules" if sel.modules else "Custom application")
    return _store(db, request, kind=body.kind, contact=body.contact, company=body.profile.company, country=body.profile.country,
                  industry=body.profile.industry, solution=solution, message=body.profile.current_process,
                  payload=body.model_dump(exclude={"website"}), mcp=body.mcp.model_dump(),
                  render=lambda ref: builder_markdown(body, ref), tasks=tasks)


@router.post("/briefs/preview")
def preview_brief(body: BuilderIn, _=Depends(same_origin)):
    """Stateless: renders the brief for review before submission. Nothing is stored."""
    return {"markdown": builder_markdown(body)}


@router.post("/briefs/pdf")
def brief_pdf(body: BuilderIn, _=Depends(same_origin)):
    pdf = markdown_to_pdf(builder_markdown(body))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="SQUBECK-project-brief.pdf"'})
