"""Admin operations (Phase 2 + 4): organizations and branches, report schedules and organization reports, email outbox.

Platform admins manage every organization. Branch and report queries still go through a session bound to the
organization in the URL, so the tenant guard (backend/tenancy.py) applies to them as it would for a client user.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import jobs, mailer
from ..config import settings
from ..database import get_db
from ..models import AdminUser, AuditLog, Branch, EmailOutbox, Organization, ReportRun, ReportSchedule
from ..modules.reportpilot import compute, render
from ..security import current_admin
from ..tenancy import DEMO_ORG, bind_tenant

router = APIRouter(prefix="/api/v1/admin", tags=["admin-ops"])

TIMEZONES = ["Asia/Jakarta", "Asia/Makassar", "Asia/Jayapura", "Asia/Singapore", "Asia/Kuala_Lumpur", "Asia/Manila", "Asia/Bangkok",
             "Asia/Ho_Chi_Minh", "Asia/Tokyo", "Asia/Dubai", "Australia/Sydney", "Europe/London", "Europe/Amsterdam", "America/New_York", "UTC"]
CURRENCIES = ["USD", "IDR", "SGD", "MYR", "PHP", "THB", "VND", "AUD", "EUR", "GBP", "JPY", "AED"]


def _emails(v: list[str]) -> list[str]:
    out = sorted({a.strip().lower() for a in v if a.strip()})
    bad = [a for a in out if not mailer.valid_address(a)]
    if bad:
        raise ValueError(f"Not a valid email address: {bad[0]}")
    if len(out) > 10:
        raise ValueError("At most 10 recipients.")
    return out


class OrgIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=160)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9](?:[a-z0-9-]{0,46}[a-z0-9])?$")
    timezone: str = "Asia/Jakarta"
    currency: str = "USD"
    notify_emails: list[str] = []
    is_active: bool = True

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v not in TIMEZONES:
            raise ValueError("Choose a listed time zone.")
        return v

    @field_validator("currency")
    @classmethod
    def _cur(cls, v):
        if v not in CURRENCIES:
            raise ValueError("Choose a listed currency.")
        return v

    @field_validator("notify_emails")
    @classmethod
    def _ne(cls, v):
        return _emails(v)


class BranchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9-]{0,15}$")
    name: str = Field(min_length=2, max_length=120)
    region: str | None = Field(default=None, max_length=80)


class ScheduleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    organization_id: int
    source: str
    day_of_month: int = Field(ge=1, le=28)
    recipients: list[str] = Field(min_length=1)
    formats: list[str] = Field(min_length=1)

    @field_validator("source")
    @classmethod
    def _src(cls, v):
        if v not in compute.SOURCES:
            raise ValueError("Unknown report.")
        return v

    @field_validator("recipients")
    @classmethod
    def _rec(cls, v):
        return _emails(v)

    @field_validator("formats")
    @classmethod
    def _fmt(cls, v):
        if not set(v) <= set(jobs.FORMATS):
            raise ValueError("Formats are pdf, xlsx and pptx.")
        return sorted(set(v), key=jobs.FORMATS.index)


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(min_length=2, max_length=80)


def _audit(db: Session, user: AdminUser, action: str, entity: str, entity_id, **detail) -> None:
    db.add(AuditLog(actor_id=user.id, action=action, entity=entity, entity_id=str(entity_id), detail={"by": user.email, **detail}))


def _org(db: Session, org_id: int) -> Organization:
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found.")
    return org


def _org_out(o: Organization, branches: int = 0) -> dict:
    return {"id": o.id, "slug": o.slug, "name": o.name, "kind": o.kind, "timezone": o.timezone, "currency": o.currency,
            "notify_emails": o.notify_emails, "is_active": o.is_active, "branches": branches, "created_at": o.created_at.isoformat()}


# ---------------------------------------------------------------- organizations & branches
@router.get("/organizations")
def list_orgs(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    counts = dict(db.execute(select(Branch.organization_id, func.count()).group_by(Branch.organization_id)).all())
    orgs = db.scalars(select(Organization).order_by(Organization.id)).all()
    return {"items": [_org_out(o, counts.get(o.id, 0)) for o in orgs], "timezones": TIMEZONES, "currencies": CURRENCIES,
            "email": {"provider": settings.email_provider, "from": settings.email_from, "env_recipients": list(settings.notify_to)},
            "cron_configured": bool(settings.cron_secret)}


@router.post("/organizations", status_code=201)
def create_org(body: OrgIn, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    slug = body.slug or re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:48] or "org"
    org = Organization(slug=slug, name=body.name.strip(), kind="client", timezone=body.timezone, currency=body.currency,
                       notify_emails=body.notify_emails, is_active=body.is_active)
    db.add(org)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"The short name '{slug}' is already used.")
    _audit(db, user, "organization.create", "organization", org.id, slug=slug)
    db.commit()
    return _org_out(org)


@router.patch("/organizations/{org_id}")
def update_org(org_id: int, body: OrgIn, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, org_id)
    if org.kind != "client" and not body.is_active:
        raise HTTPException(409, "Built-in organizations cannot be deactivated.")
    changed = {k: v for k, v in body.model_dump(exclude={"slug"}).items() if getattr(org, k) != v}
    for k, v in changed.items():
        setattr(org, k, v)
    if changed:
        _audit(db, user, "organization.update", "organization", org.id, fields=sorted(changed))
    db.commit()
    return _org_out(org)


@router.get("/organizations/{org_id}/branches")
def list_branches(org_id: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    _org(db, org_id)
    bind_tenant(db, org_id)
    return {"items": [{"id": b.id, "code": b.code, "name": b.name, "region": b.region, "is_active": b.is_active}
                      for b in db.scalars(select(Branch).order_by(Branch.code)).all()]}


@router.post("/organizations/{org_id}/branches", status_code=201)
def add_branch(org_id: int, body: BranchIn, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    _org(db, org_id)
    bind_tenant(db, org_id)
    b = Branch(code=body.code, name=body.name.strip(), region=(body.region or "").strip() or None)
    db.add(b)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, f"Branch code {body.code} already exists in this organization.")
    _audit(db, user, "branch.create", "branch", b.id, organization_id=org_id, code=body.code)
    db.commit()
    return {"id": b.id, "code": b.code, "name": b.name, "region": b.region, "is_active": b.is_active}


@router.delete("/organizations/{org_id}/branches/{branch_id}", status_code=204)
def delete_branch(org_id: int, branch_id: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    bind_tenant(db, org_id)
    b = db.get(Branch, branch_id)  # filtered by the tenant guard: another organization's branch is "not found"
    if not b:
        raise HTTPException(404, "Branch not found in this organization.")
    db.delete(b)
    _audit(db, user, "branch.delete", "branch", branch_id, organization_id=org_id)
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- schedules & organization reports
def _sched_out(s: ReportSchedule, org_name: str = "") -> dict:
    return {"id": s.id, "organization_id": s.organization_id, "organization": org_name, "source": s.source,
            "source_label": compute.SOURCES.get(s.source, s.source), "day_of_month": s.day_of_month, "recipients": s.recipients,
            "formats": s.formats, "is_active": s.is_active, "last_period": s.last_period,
            "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
            "next_period": jobs.target_period(datetime.now(timezone.utc))}


@router.get("/schedules")
def list_schedules(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    names = dict(db.execute(select(Organization.id, Organization.name)).all())
    rows = db.scalars(select(ReportSchedule).order_by(ReportSchedule.id)).all()
    orgs = [{"id": i, "name": n} for i, n in names.items()]
    return {"items": [_sched_out(s, names.get(s.organization_id, "")) for s in rows], "sources": compute.SOURCES,
            "formats": list(jobs.FORMATS), "organizations": orgs}


@router.post("/schedules", status_code=201)
def create_schedule(body: ScheduleIn, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, body.organization_id)
    if org.slug == DEMO_ORG:
        raise HTTPException(422, "The public demo organization cannot receive scheduled reports.")
    s = ReportSchedule(**body.model_dump())
    db.add(s)
    db.flush()
    _audit(db, user, "schedule.create", "report_schedule", s.id, organization_id=org.id, source=body.source)
    db.commit()
    return _sched_out(s, org.name)


@router.patch("/schedules/{sid}")
def update_schedule(sid: int, body: ScheduleUpdate, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    s = db.get(ReportSchedule, sid)
    if not s:
        raise HTTPException(404, "Schedule not found.")
    s.is_active = body.is_active
    _audit(db, user, "schedule.update", "report_schedule", sid, is_active=body.is_active)
    db.commit()
    return _sched_out(s)


@router.delete("/schedules/{sid}", status_code=204)
def delete_schedule(sid: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    s = db.get(ReportSchedule, sid)
    if not s:
        raise HTTPException(404, "Schedule not found.")
    db.delete(s)
    _audit(db, user, "schedule.delete", "report_schedule", sid)
    db.commit()
    return Response(status_code=204)


@router.post("/schedules/{sid}/run", status_code=201)
def run_now(sid: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    """Generate this schedule's report for the latest complete period now, even if it already ran (new version)."""
    s = db.get(ReportSchedule, sid)
    if not s:
        raise HTTPException(404, "Schedule not found.")
    now = datetime.now(timezone.utc)
    period = jobs.target_period(now)
    if not period:
        raise HTTPException(409, "No complete month of data is available yet.")
    run = jobs.run_schedule(db, s, period, now, actor=user.email)
    mailer.deliver_due(db, limit=5)
    return _run_out(run)


def _run_out(r: ReportRun) -> dict:
    return {"id": r.id, "organization_id": r.organization_id, "source": r.source, "title": r.snapshot.get("title"), "period": r.period,
            "version": r.version, "status": r.status, "reviewer": r.reviewer, "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "created_at": r.created_at.isoformat(), "origin": "Schedule" if r.session_key.startswith("schedule:") else "Manual"}


def _org_run(db: Session, org_id: int, rid: int) -> ReportRun:
    bind_tenant(db, org_id)
    r = db.get(ReportRun, rid)
    if not r:
        raise HTTPException(404, "Report not found in this organization.")
    return r


@router.get("/organizations/{org_id}/reports")
def org_reports(org_id: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, org_id)
    if org.slug == DEMO_ORG:
        raise HTTPException(422, "Public demo reports belong to anonymous visitors and are not listed here.")
    bind_tenant(db, org_id)
    rows = db.scalars(select(ReportRun).order_by(ReportRun.created_at.desc()).limit(50)).all()
    return {"organization": org.name, "items": [_run_out(r) for r in rows]}


@router.post("/organizations/{org_id}/reports/{rid}/approve")
def approve_org_report(org_id: int, rid: int, body: ApproveIn, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    r = _org_run(db, org_id, rid)
    if r.status == "Approved":
        raise HTTPException(409, "Already approved. Run the schedule again to create a new version.")
    r.status, r.reviewer, r.approved_at = "Approved", re.sub(r"\s+", " ", body.reviewer).strip(), datetime.now(timezone.utc)
    _audit(db, user, "report.approve", "report_run", rid, organization_id=org_id)
    db.commit()
    return _run_out(r)


@router.get("/organizations/{org_id}/reports/{rid}/download")
def download_org_report(org_id: int, rid: int, format: str = Query(pattern="^(pdf|xlsx|pptx)$"), db: Session = Depends(get_db),
                        user: AdminUser = Depends(current_admin)):
    r = _org_run(db, org_id, rid)
    return Response(render.render(r, format), media_type=render.MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="{render.filename(r, format)}"'})


# ---------------------------------------------------------------- outbox
@router.get("/outbox")
def outbox(status: str | None = Query(None, pattern="^(Queued|Sent|Failed)$"), page: int = Query(1, ge=1, le=1000),
           db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    q = select(EmailOutbox)
    if status:
        q = q.where(EmailOutbox.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(EmailOutbox.id.desc()).offset((page - 1) * 20).limit(20)).all()
    counts = dict(db.execute(select(EmailOutbox.status, func.count()).group_by(EmailOutbox.status)).all())
    return {"total": total, "page": page, "size": 20, "counts": {k: counts.get(k, 0) for k in ("Queued", "Sent", "Failed")},
            "provider": settings.email_provider,
            "items": [{"id": m.id, "to": m.to, "subject": m.subject, "kind": m.kind, "status": m.status, "attempts": m.attempts,
                       "last_error": m.last_error, "provider": m.provider, "attachments": [a["filename"] for a in m.attachments],
                       "created_at": m.created_at.isoformat(), "sent_at": m.sent_at.isoformat() if m.sent_at else None} for m in rows]}


@router.post("/outbox/{mid}/retry")
def retry(mid: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    m = db.get(EmailOutbox, mid)
    if not m:
        raise HTTPException(404, "Message not found.")
    if m.status == "Sent":
        raise HTTPException(409, "Already sent.")
    m.status, m.attempts, m.next_attempt_at = "Queued", 0, datetime.now(timezone.utc)
    _audit(db, user, "email.retry", "email", mid)
    db.commit()
    result = mailer.deliver_due(db, limit=5)
    return {"status": db.get(EmailOutbox, mid).status, "delivery": result}


@router.post("/outbox/test", status_code=201)
def send_test(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    m = mailer.enqueue(db, to=[user.email], subject="SQUBECK test email",
                       body=f"This is a test from the SQUBECK admin area ({settings.site_url}). Provider: {settings.email_provider}.",
                       kind="admin.test")
    _audit(db, user, "email.test", "email", "*")
    db.commit()
    result = mailer.deliver_due(db, limit=5)
    return {"id": m.id if m else None, "status": db.get(EmailOutbox, m.id).status if m else "Not queued", "provider": settings.email_provider, "delivery": result}


@router.post("/cron/run")
def run_tick(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    """Same work as the cron tick, started by an admin (useful before cron is configured)."""
    out = jobs.tick(db)
    _audit(db, user, "cron.manual", "cron", "tick")
    db.commit()
    return out
