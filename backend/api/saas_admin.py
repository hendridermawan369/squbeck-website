"""Admin: tenant provisioning and subscriptions, support desk, health monitoring, tenant backup and restore (Phase 7)."""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .. import mailer
from ..config import settings
from ..database import get_db
from ..models import (AdminUser, AppEvent, AuditLog, BackupRun, ClientUser, EmailOutbox, Organization, Subscription, SubscriptionEvent,
                      SupportMessage, SupportTicket)
from ..modules.saas import backup as B
from ..modules.saas import core as S
from ..security import current_admin
from . import demos
from .admin_ops import CURRENCIES, TIMEZONES

router = APIRouter(prefix="/api/v1/admin", tags=["admin-saas"])
MAX_RESTORE_BYTES = 20 * 1024 * 1024


def today() -> date:
    return datetime.now(timezone.utc).date()


def _org(db: Session, org_id: int) -> Organization:
    org = db.get(Organization, org_id)
    if not org or org.kind != "client":
        raise HTTPException(404, "Client organization not found.")
    return org


def _sub(db: Session, org_id: int) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.organization_id == org_id))
    if not sub:
        raise HTTPException(404, "This organization has no subscription. Provision it from the Subscriptions page.")
    return sub


# ------------------------------------------------------------------------------------------------ tenants
class ProvisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=1, max_length=48)
    plan: str
    owner_name: str = Field(min_length=2, max_length=120)
    owner_email: str = Field(min_length=3, max_length=254)
    billing_email: str | None = Field(None, max_length=254)
    timezone: str = "Asia/Jakarta"
    currency: str = "USD"
    branch_name: str = Field("Head office", max_length=120)

    @field_validator("owner_email", "billing_email")
    @classmethod
    def _mail(cls, v):
        if v is None or v == "":
            return None
        v = v.strip().lower()
        if not mailer.valid_address(v):
            raise ValueError("Enter a valid email address.")
        return v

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


def tenant_row(db: Session, org: Organization, now: datetime) -> dict:
    sub = db.scalar(select(Subscription).where(Subscription.organization_id == org.id))
    used = db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.organization_id == org.id, ClientUser.is_active.is_(True)))
    open_t = db.scalars(select(SupportTicket).where(SupportTicket.organization_id == org.id, SupportTicket.status.in_(["Open", "In progress", "Waiting on client"]))).all()
    last_backup = db.scalar(select(func.max(BackupRun.created_at)).where(BackupRun.organization_id == org.id, BackupRun.kind == "export"))
    return {"id": org.id, "name": org.name, "slug": org.slug, "active": org.is_active, "timezone": org.timezone, "currency": org.currency,
            "plan": sub.plan if sub else None, "plan_name": S.PLANS[sub.plan]["name"] if sub else None, "status": sub.status if sub else "No subscription",
            "seats": sub.seats if sub else 0, "seats_used": used, "renews_on": sub.renews_on.isoformat() if sub else None,
            "open_tickets": len(open_t), "breached": sum(S.sla_state(t, now) == "Breached" for t in open_t),
            "last_backup": last_backup.isoformat() if last_backup else None}


@router.get("/tenants")
def tenants(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    now = datetime.now(timezone.utc)
    orgs = db.scalars(select(Organization).where(Organization.kind == "client").order_by(Organization.name)).all()
    return {"items": [tenant_row(db, o, now) for o in orgs], "plans": {k: {"name": v["name"], "seats": v["seats"], "term_months": v["term_months"],
                                                                          "summary": v["summary"], "support": v["support"], "mcp": v["mcp"]} for k, v in S.PLANS.items()},
            "timezones": TIMEZONES, "currencies": CURRENCIES, "trial_days": S.TRIAL_DAYS, "grace_days": S.GRACE_DAYS}


@router.post("/tenants", status_code=201)
def provision(body: ProvisionIn, tasks: BackgroundTasks, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    try:
        org, sub, owner, link = S.provision(db, name=body.name.strip(), slug=body.slug.strip().lower(), plan=body.plan, owner_name=body.owner_name.strip(),
                                            owner_email=body.owner_email, timezone_=body.timezone, currency=body.currency, branch_name=body.branch_name.strip(),
                                            billing_email=body.billing_email, actor=user.email, actor_id=user.id, today=today())
    except S.LifecycleError as e:
        db.rollback()
        raise HTTPException(422, str(e))
    db.commit()
    tasks.add_task(mailer.deliver_in_background)
    return {"tenant": tenant_row(db, org, datetime.now(timezone.utc)), "invite_link": link}


@router.get("/tenants/{org_id}")
def tenant(org_id: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, org_id)
    now = datetime.now(timezone.utc)
    sub = db.scalar(select(Subscription).where(Subscription.organization_id == org.id))
    users = db.scalars(select(ClientUser).where(ClientUser.organization_id == org.id).order_by(ClientUser.name)).all()
    events = db.scalars(select(SubscriptionEvent).where(SubscriptionEvent.organization_id == org.id).order_by(SubscriptionEvent.created_at.desc()).limit(40)).all()
    backups = db.scalars(select(BackupRun).where(BackupRun.organization_id == org.id).order_by(BackupRun.created_at.desc()).limit(10)).all()
    return {**tenant_row(db, org, now), "billing_email": sub.billing_email if sub else None, "started_on": sub.started_on.isoformat() if sub else None,
            "actions": [a for a, (frm, _) in S.TRANSITIONS.items() if sub and sub.status in frm],
            "users": [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.is_active, "invited": bool(u.invite_hash and not u.password_hash),
                       "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None} for u in users],
            "events": [{"action": e.action, "from": e.from_status, "to": e.to_status, "actor": e.actor, "detail": e.detail, "at": e.created_at.isoformat()} for e in events],
            "backups": [backup_out(b) for b in backups]}


class SubActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: str = Field(pattern="^(activate|renew|suspend|reinstate|cancel|change_plan|billing|start_trial)$")
    reason: str | None = Field(None, max_length=300)
    plan: str | None = None
    seats: int | None = Field(None, ge=1, le=500)
    billing_email: str | None = Field(None, max_length=254)


@router.post("/tenants/{org_id}/subscription")
def subscription_action(org_id: int, body: SubActionIn, tasks: BackgroundTasks, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, org_id)
    if body.action == "start_trial":
        if db.scalar(select(Subscription.id).where(Subscription.organization_id == org.id)):
            raise HTTPException(409, "This organization already has a subscription.")
        if body.plan not in S.PLANS:
            raise HTTPException(422, "Choose a plan.")
        sub = Subscription(organization_id=org.id, plan=body.plan, status="Trial", seats=S.PLANS[body.plan]["seats"], started_on=today(),
                           renews_on=today() + timedelta(days=S.TRIAL_DAYS), billing_email=(org.notify_emails or [None])[0])
        db.add(sub)
        db.flush()
        S.event(db, sub, "start_trial", None, user.email, plan=body.plan)
        S.audit(db, "subscription.start_trial", "subscription", sub.id, user.id, organization_id=org.id, plan=body.plan)
        db.commit()
        return tenant(org_id, db, user)
    sub = _sub(db, org.id)
    if body.action in ("suspend", "cancel") and not (body.reason or "").strip():
        raise HTTPException(422, "Give a reason; it is kept in the subscription history.")
    if body.action == "billing":
        addr = (body.billing_email or "").strip().lower()
        if not mailer.valid_address(addr):
            raise HTTPException(422, "Enter a valid billing email.")
        sub.billing_email = addr
        S.event(db, sub, "billing_email", sub.status, user.email, billing_email=addr)
    else:
        try:
            S.apply_action(db, sub, body.action, user.email, user.id, today(), reason=body.reason, plan=body.plan, seats=body.seats)
        except S.LifecycleError as e:
            db.rollback()
            raise HTTPException(409, str(e))
        if body.action in ("activate", "renew", "suspend", "reinstate", "cancel") and sub.billing_email:
            mailer.enqueue(db, to=[sub.billing_email], kind=f"subscription.{body.action}", organization_id=org.id,
                           subject=f"{org.name}: subscription {sub.status.lower()}",
                           body=f"The {S.PLANS[sub.plan]['name']} for {org.name} is now {sub.status.lower()}"
                                + (f", renewing on {sub.renews_on:%d %B %Y}" if sub.status == "Active" else "") + ".\n"
                                + (f"\nReason: {body.reason}\n" if body.reason else ""))
            tasks.add_task(mailer.deliver_in_background)
    db.commit()
    return tenant(org_id, db, user)


@router.post("/tenants/{org_id}/users/{uid}/invite")
def resend_invite(org_id: int, uid: int, tasks: BackgroundTasks, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, org_id)
    u = db.scalar(select(ClientUser).where(ClientUser.id == uid, ClientUser.organization_id == org.id))
    if not u or not u.is_active:
        raise HTTPException(404, "User not found.")
    link = S.send_invite(db, org, u, user.email)
    S.audit(db, "tenant.invite_resent", "client_user", u.id, user.id, organization_id=org.id)
    db.commit()
    tasks.add_task(mailer.deliver_in_background)
    return {"invite_link": link}


# ------------------------------------------------------------------------------------------------ support desk
@router.get("/support")
def support_queue(status: str | None = Query(None, max_length=20), priority: str | None = Query(None, pattern="^P[123]$"), open_only: bool = True,
                  db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    q = select(SupportTicket, Organization.name).join(Organization, Organization.id == SupportTicket.organization_id).where(SupportTicket.status != "Draft")
    if status:
        q = q.where(SupportTicket.status == status)
    elif open_only:
        q = q.where(SupportTicket.status.in_(["Open", "In progress", "Waiting on client"]))
    if priority:
        q = q.where(SupportTicket.priority == priority)
    now = datetime.now(timezone.utc)
    rows = db.execute(q.order_by(SupportTicket.sla_due_at.is_(None), SupportTicket.sla_due_at, SupportTicket.created_at)).all()
    items = [{"id": t.id, "reference": t.reference, "organization": name, "subject": t.subject, "category": t.category, "priority": t.priority, "status": t.status,
              "created_by": t.created_by_name, "created_at": t.created_at.isoformat(), "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
              "sla": S.sla_state(t, now), "source": t.source} for t, name in rows]
    return {"items": items, "statuses": [s for s in ["Open", "In progress", "Waiting on client", "Resolved", "Closed"]],
            "counts": {"breached": sum(i["sla"] == "Breached" for i in items), "due_soon": sum(i["sla"] == "Due soon" for i in items)}}


def _ticket(db: Session, tid: int) -> SupportTicket:
    t = db.get(SupportTicket, tid)
    if not t or t.status == "Draft":
        raise HTTPException(404, "Ticket not found.")
    return t


@router.get("/support/{tid}")
def support_ticket(tid: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    t = _ticket(db, tid)
    org = db.get(Organization, t.organization_id)
    msgs = db.scalars(select(SupportMessage).where(SupportMessage.ticket_id == t.id).order_by(SupportMessage.created_at)).all()
    return {"id": t.id, "reference": t.reference, "organization": org.name, "subject": t.subject, "category": t.category, "priority": t.priority,
            "status": t.status, "sla": S.sla_state(t, datetime.now(timezone.utc)), "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
            "first_response_at": t.first_response_at.isoformat() if t.first_response_at else None, "created_by": t.created_by_name,
            "messages": [{"author": m.author_name, "kind": m.author_kind, "body": m.body, "internal": m.internal, "at": m.created_at.isoformat()} for m in msgs]}


class StaffReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=5000)
    internal: bool = False
    status: str = Field("Waiting on client", pattern="^(Open|In progress|Waiting on client|Resolved|Closed)$")


@router.post("/support/{tid}/messages", status_code=201)
def staff_reply(tid: int, body: StaffReplyIn, tasks: BackgroundTasks, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    t = _ticket(db, tid)
    now = datetime.now(timezone.utc)
    db.add(SupportMessage(organization_id=t.organization_id, ticket_id=t.id, author_kind="staff", author_name="SQUBECK support", body=body.body.strip(),
                          internal=body.internal))
    if not body.internal:
        t.first_response_at = t.first_response_at or now
        if t.created_by_id:
            client = db.get(ClientUser, t.created_by_id)
            if client and client.is_active:
                mailer.enqueue(db, to=[client.email], kind="support.reply", organization_id=t.organization_id,
                               subject=f"Re: {t.subject} ({t.reference})",
                               body=f"{body.body.strip()}\n\n— SQUBECK support\nView the ticket: {settings.site_url.rstrip('/')}/portal#support\n")
                tasks.add_task(mailer.deliver_in_background)
    t.status = body.status
    if body.status in ("Resolved", "Closed"):
        t.resolved_at = t.resolved_at or now
    t.updated_at = now
    S.audit(db, "support.reply", "support_ticket", t.id, user.id, internal=body.internal, status=body.status)
    db.commit()
    return support_ticket(tid, db, user)


# ------------------------------------------------------------------------------------------------ backups
def backup_out(b: BackupRun) -> dict:
    return {"id": b.id, "kind": b.kind, "status": b.status, "checksum": b.checksum, "size_bytes": b.size_bytes, "counts": b.counts,
            "restored_org_id": b.restored_org_id, "actor": b.actor, "at": b.created_at.isoformat()}


@router.get("/tenants/{org_id}/export")
def export_tenant(org_id: int, db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    org = _org(db, org_id)
    doc, meta = B.export(db, org)
    db.add(BackupRun(organization_id=org.id, kind="export", status="Completed", checksum=meta["checksum"], size_bytes=meta["size"], counts=meta["counts"],
                     actor=user.email))
    S.audit(db, "backup.export", "organization", org.id, user.id, checksum=meta["checksum"], rows=sum(meta["counts"].values()))
    db.commit()
    name = f"squbeck-{org.slug}-{datetime.now(timezone.utc):%Y%m%d-%H%M}.json"
    return Response(json.dumps(doc, ensure_ascii=False), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/backups/restore", status_code=201)
async def restore(file: UploadFile = File(...), db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    raw = await file.read(MAX_RESTORE_BYTES + 1)
    if len(raw) > MAX_RESTORE_BYTES:
        raise HTTPException(413, "The export is larger than 20 MB.")
    try:
        doc = json.loads(raw)
        org, counts = B.restore(db, doc, today())
    except (ValueError, B.BackupError) as e:
        db.rollback()
        db.add(AppEvent(level="warning", kind="backup.restore_rejected", path="/api/v1/admin/backups/restore", detail={"reason": str(e)[:200], "by": user.email}))
        db.commit()
        raise HTTPException(422, str(e) if isinstance(e, B.BackupError) else "The file is not valid JSON.")
    run = BackupRun(organization_id=org.id, kind="restore", status="Completed", checksum=doc["checksum"], size_bytes=len(raw), counts=counts,
                    restored_org_id=org.id, actor=user.email)
    db.add(run)
    S.audit(db, "backup.restore", "organization", org.id, user.id, source=doc["payload"]["organization"]["slug"], rows=sum(counts.values()))
    db.commit()
    return {"organization": {"id": org.id, "slug": org.slug, "name": org.name, "active": org.is_active}, "counts": counts,
            "next": "The restored workspace is inactive. Check it, activate the organization, then resend invitations: passwords and API keys are not part of an export."}


@router.get("/backups")
def backups(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    rows = db.execute(select(BackupRun, Organization.name).outerjoin(Organization, Organization.id == BackupRun.organization_id)
                      .order_by(BackupRun.created_at.desc()).limit(50)).all()
    return {"items": [{**backup_out(b), "organization": name} for b, name in rows]}


# ------------------------------------------------------------------------------------------------ monitoring
def health_report(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    checks = []

    def add(name, state, value, detail=""):
        checks.append({"check": name, "state": state, "value": value, "detail": detail})

    t0 = time.perf_counter()
    db.execute(text("SELECT 1"))
    ms = round((time.perf_counter() - t0) * 1000, 1)
    add("Database", "ok" if ms < 250 else "warn", f"{ms} ms", f"{db.get_bind().dialect.name}; round trip for SELECT 1")

    queued = db.scalar(select(func.count()).select_from(EmailOutbox).where(EmailOutbox.status == "Queued")) or 0
    failed = db.scalar(select(func.count()).select_from(EmailOutbox).where(EmailOutbox.status == "Failed")) or 0
    oldest = db.scalar(select(func.min(EmailOutbox.created_at)).where(EmailOutbox.status == "Queued"))
    age = int((now - (oldest if oldest.tzinfo else oldest.replace(tzinfo=timezone.utc))).total_seconds() // 60) if oldest else 0
    add("Email outbox", "bad" if failed else "warn" if age > 60 or settings.email_provider == "none" else "ok", f"{queued} queued · {failed} failed",
        f"provider: {settings.email_provider}" + (f"; oldest queued {age} min" if queued else ""))

    last = db.scalar(select(func.max(AuditLog.created_at)).where(AuditLog.action == "cron.tick"))
    cage = int((now - (last if last.tzinfo else last.replace(tzinfo=timezone.utc))).total_seconds() // 3600) if last else None
    add("Scheduled jobs (cron)", "ok" if cage is not None and cage <= 26 else "warn", f"last tick {cage} h ago" if cage is not None else "never ran",
        "CRON_SECRET configured" if settings.cron_secret else "CRON_SECRET not set: schedules, renewals and email retries need a cron trigger")

    since = now - timedelta(hours=24)
    errors = db.scalars(select(AppEvent).where(AppEvent.level == "error", AppEvent.created_at >= since).order_by(AppEvent.created_at.desc())).all()
    add("Unhandled errors, 24 h", "ok" if not errors else "warn" if len(errors) < 5 else "bad", str(len(errors)),
        "; ".join(sorted({f"{e.path} ({e.detail.get('type', '')})" for e in errors[:5]})) or "none")

    subs = db.execute(select(Subscription.status, func.count()).group_by(Subscription.status)).all()
    by = dict(subs)
    add("Subscriptions", "warn" if by.get("Past due") or by.get("Suspended") else "ok", ", ".join(f"{k} {v}" for k, v in sorted(by.items())) or "none",
        f"Past due becomes Suspended after {S.GRACE_DAYS} days")

    open_t = db.scalars(select(SupportTicket).where(SupportTicket.status.in_(["Open", "In progress"]))).all()
    breached = sum(S.sla_state(t, now) == "Breached" for t in open_t)
    add("Support first response", "bad" if breached else "ok", f"{len(open_t)} open · {breached} breached", "business-hours targets per plan")

    stale = []
    for org in db.scalars(select(Organization).where(Organization.kind == "client", Organization.is_active.is_(True))).all():
        lb = db.scalar(select(func.max(BackupRun.created_at)).where(BackupRun.organization_id == org.id, BackupRun.kind == "export"))
        if not lb or (now - (lb if lb.tzinfo else lb.replace(tzinfo=timezone.utc))).days > 30:
            stale.append(org.slug)
    add("Tenant exports in last 30 days", "warn" if stale else "ok", f"{len(stale)} workspace(s) without one" if stale else "all current",
        ", ".join(stale[:6]) + ("; database-level backups are the managed PostgreSQL provider's point-in-time recovery" if stale else ""))

    try:
        add("Demo data store", "ok", f"data to {demos.as_of():%d %b %Y}", f"{demos.DEMO_DB.stat().st_size / 1e6:.1f} MB, read-only")
    except Exception as e:  # noqa: BLE001
        add("Demo data store", "bad", "unavailable", str(e)[:120])
    worst = "bad" if any(c["state"] == "bad" for c in checks) else "warn" if any(c["state"] == "warn" for c in checks) else "ok"
    return {"status": worst, "checked_at": now.isoformat(timespec="seconds"), "environment": settings.env, "checks": checks,
            "recent_errors": [{"at": e.created_at.isoformat(), "path": e.path, "detail": e.detail} for e in errors[:10]]}


@router.get("/health")
def health(db: Session = Depends(get_db), user: AdminUser = Depends(current_admin)):
    return health_report(db)
