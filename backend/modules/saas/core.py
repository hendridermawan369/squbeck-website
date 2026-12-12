"""SaaS operations: plans, subscription lifecycle, provisioning, support SLA, API keys.

Plans set limits (seats, support targets, which portal features apply); they carry no price. Prices are agreed per
contract and never shown on the site. Every lifecycle change writes a SubscriptionEvent and an audit log row.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ... import mailer
from ...config import settings
from ...models import ApiKey, AuditLog, Branch, ClientUser, Organization, Subscription, SubscriptionEvent, SupportMessage, SupportTicket

PLANS: dict[str, dict] = {
    "pilot": {"name": "Paid pilot", "term_months": 3, "seats": 5, "mcp": False,
              "support": {"P1": 8, "P2": 16, "P3": 40}, "summary": "One workflow, one branch, weekly review; ends with a go/no-go decision."},
    "standard": {"name": "Standard subscription", "term_months": 12, "seats": 15, "mcp": True,
                 "support": {"P1": 4, "P2": 8, "P3": 24}, "summary": "Hosted application, monthly reports, business-hours support."},
    "managed": {"name": "Managed service", "term_months": 12, "seats": 50, "mcp": True,
                "support": {"P1": 2, "P2": 6, "P3": 16}, "summary": "Hosted application, named support contact, monthly operations review."},
}
TRIAL_DAYS = 30
GRACE_DAYS = 14
REMIND_DAYS = 14
TRANSITIONS = {  # action -> allowed from-statuses, resulting status
    "activate": ({"Trial"}, "Active"),
    "renew": ({"Active", "Past due"}, "Active"),
    "suspend": ({"Trial", "Active", "Past due"}, "Suspended"),
    "reinstate": ({"Suspended"}, "Active"),
    "cancel": ({"Trial", "Active", "Past due", "Suspended"}, "Cancelled"),
}
PORTAL_OPEN = {"Trial", "Active", "Past due", "Suspended"}   # Suspended: read-only; Cancelled: no sign-in
PORTAL_WRITE = {"Trial", "Active", "Past due"}
MCP_OPEN = {"Trial", "Active", "Past due"}
TICKET_CATEGORIES = ["Question", "Problem", "Data correction", "Change request", "Access"]
TICKET_PRIORITY = {"P1": "P1 · work stopped", "P2": "P2 · degraded", "P3": "P3 · question or request"}
SCOPES = {"read": "Read dashboards, reports, tickets and the subscription", "tickets:draft": "Draft support tickets for a manager to submit"}
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,46}[a-z0-9])?$")


class LifecycleError(ValueError):
    pass


def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def audit(db: Session, action: str, entity: str, entity_id, actor_id: int | None = None, **detail) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, entity=entity, entity_id=str(entity_id), detail=detail))


def event(db: Session, sub: Subscription, action: str, before: str | None, actor: str, **detail) -> None:
    db.add(SubscriptionEvent(organization_id=sub.organization_id, action=action, from_status=before, to_status=sub.status, actor=actor, detail=detail))


def invite_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def invite_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def send_invite(db: Session, org: Organization, user: ClientUser, inviter: str) -> str:
    raw, h = invite_token()
    user.invite_hash, user.invite_expires_at = h, datetime.now(timezone.utc) + timedelta(days=7)
    link = f"{settings.site_url.rstrip('/')}/portal/invite/{raw}"
    mailer.enqueue(db, to=[user.email], kind="portal.invite", organization_id=org.id,
                   subject=f"Your access to the {org.name} workspace on SQUBECK",
                   body=(f"Hello {user.name},\n\n{inviter} invited you to the {org.name} workspace (role: {user.role}).\n\n"
                         f"Set your password within 7 days: {link}\n\nWorkspace: {org.slug}\n\nIf you did not expect this, ignore this email.\n"))
    return link


def provision(db: Session, *, name: str, slug: str, plan: str, owner_name: str, owner_email: str, timezone_: str, currency: str,
              branch_name: str, billing_email: str | None, actor: str, actor_id: int | None, today: date) -> tuple[Organization, Subscription, ClientUser, str]:
    """Create organization, first branch, trial subscription and the owner's invitation in one transaction (commit by caller)."""
    if plan not in PLANS:
        raise LifecycleError("Choose a plan.")
    if not SLUG_RE.match(slug):
        raise LifecycleError("Workspace ID: lowercase letters, digits and hyphens, 1–48 characters.")
    if db.scalar(select(Organization.id).where(Organization.slug == slug)):
        raise LifecycleError(f"The workspace ID '{slug}' is taken.")
    org = Organization(slug=slug, name=name, kind="client", timezone=timezone_, currency=currency, notify_emails=[owner_email])
    db.add(org)
    db.flush()
    db.add(Branch(organization_id=org.id, code="HQ", name=branch_name or "Head office"))
    sub = Subscription(organization_id=org.id, plan=plan, status="Trial", seats=PLANS[plan]["seats"], started_on=today,
                       renews_on=today + timedelta(days=TRIAL_DAYS), billing_email=billing_email or owner_email)
    db.add(sub)
    user = ClientUser(organization_id=org.id, email=owner_email.lower(), name=owner_name, role="owner")
    db.add(user)
    db.flush()
    event(db, sub, "provision", None, actor, plan=plan, trial_days=TRIAL_DAYS)
    link = send_invite(db, org, user, actor)
    audit(db, "tenant.provision", "organization", org.id, actor_id, plan=plan, owner=owner_email)
    return org, sub, user, link


def apply_action(db: Session, sub: Subscription, action: str, actor: str, actor_id: int | None, today: date, **opts) -> Subscription:
    if action == "change_plan":
        plan, seats = opts.get("plan") or sub.plan, int(opts.get("seats") or sub.seats)
        if plan not in PLANS:
            raise LifecycleError("Choose a plan.")
        used = db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.organization_id == sub.organization_id, ClientUser.is_active.is_(True)))
        if seats < used:
            raise LifecycleError(f"{used} active users already; deactivate users before lowering seats to {seats}.")
        before = {"plan": sub.plan, "seats": sub.seats}
        sub.plan, sub.seats = plan, seats
        event(db, sub, "change_plan", sub.status, actor, before=before, after={"plan": plan, "seats": seats})
        audit(db, "subscription.change_plan", "subscription", sub.id, actor_id, before=before, plan=plan, seats=seats)
        return sub
    if action not in TRANSITIONS:
        raise LifecycleError("Unknown action.")
    allowed, to = TRANSITIONS[action]
    if sub.status not in allowed:
        raise LifecycleError(f"Cannot {action} a subscription that is {sub.status.lower()}.")
    before = sub.status
    term = PLANS[sub.plan]["term_months"]
    if action == "activate":
        sub.started_on, sub.renews_on = today, add_months(today, term)
    elif action == "renew":
        sub.renews_on = add_months(max(sub.renews_on, today), term)
    elif action == "reinstate" and sub.renews_on < today:
        sub.renews_on = add_months(today, term)
    sub.status = to
    sub.reminded_for = None if action in ("activate", "renew", "reinstate") else sub.reminded_for
    event(db, sub, action, before, actor, reason=opts.get("reason") or "", renews_on=sub.renews_on.isoformat())
    audit(db, f"subscription.{action}", "subscription", sub.id, actor_id, before=before, after=to, reason=opts.get("reason") or "")
    return sub


def lifecycle(db: Session, today: date) -> dict:
    """Daily: renewal reminders, Active → Past due at renewal date, Past due → Suspended after the grace period,
    Trial → Suspended at trial end. Idempotent (a second run the same day changes nothing)."""
    out = {"reminded": 0, "past_due": 0, "suspended": 0}
    for sub in db.scalars(select(Subscription).where(Subscription.status.in_(["Trial", "Active", "Past due"]))).all():
        org = db.get(Organization, sub.organization_id)
        to = [sub.billing_email] if sub.billing_email else []
        if sub.status == "Active" and sub.renews_on < today:
            sub.status = "Past due"
            event(db, sub, "auto_past_due", "Active", "cron", renews_on=sub.renews_on.isoformat())
            mailer.enqueue(db, to=to, kind="subscription.past_due", organization_id=org.id, subject=f"{org.name}: subscription renewal is past due",
                           body=f"The {PLANS[sub.plan]['name']} for {org.name} was due for renewal on {sub.renews_on:%d %B %Y}. Access continues for "
                                f"{GRACE_DAYS} days; after that the workspace becomes read-only. Reply to this email to renew.\n")
            out["past_due"] += 1
        elif sub.status == "Past due" and sub.renews_on + timedelta(days=GRACE_DAYS) < today:
            sub.status = "Suspended"
            event(db, sub, "auto_suspend", "Past due", "cron", grace_days=GRACE_DAYS)
            mailer.enqueue(db, to=to, kind="subscription.suspended", organization_id=org.id, subject=f"{org.name}: workspace is read-only",
                           body=f"The renewal for {org.name} is {GRACE_DAYS} days overdue, so the workspace is now read-only. Data is kept. Reply to reinstate.\n")
            out["suspended"] += 1
        elif sub.status == "Trial" and sub.renews_on < today:
            sub.status = "Suspended"
            event(db, sub, "trial_ended", "Trial", "cron")
            mailer.enqueue(db, to=to, kind="subscription.trial_ended", organization_id=org.id, subject=f"{org.name}: trial ended",
                           body=f"The trial for {org.name} ended on {sub.renews_on:%d %B %Y}. The workspace is read-only until the subscription is activated.\n")
            out["suspended"] += 1
        elif sub.status in ("Active", "Trial") and 0 <= (sub.renews_on - today).days <= REMIND_DAYS and sub.reminded_for != sub.renews_on:
            sub.reminded_for = sub.renews_on
            what = "trial ends" if sub.status == "Trial" else "subscription renews"
            mailer.enqueue(db, to=to, kind="subscription.reminder", organization_id=org.id, subject=f"{org.name}: {what} on {sub.renews_on:%d %B %Y}",
                           body=f"Reminder: the {what} on {sub.renews_on:%d %B %Y} ({PLANS[sub.plan]['name']}, {sub.seats} seats).\n")
            out["reminded"] += 1
    return out


# ------------------------------------------------------------------------------------------------ support
def add_business_hours(start: datetime, hours: float, tz: str, start_hour: int = 8, end_hour: int = 17) -> datetime:
    """Due time: ``hours`` of Monday–Friday business time after ``start`` in the organization's time zone (UTC result)."""
    z = ZoneInfo(tz)
    t = start.astimezone(z)
    left = hours * 3600.0
    while left > 0:
        day_start, day_end = datetime.combine(t.date(), time(start_hour), z), datetime.combine(t.date(), time(end_hour), z)
        if t.weekday() >= 5 or t >= day_end:
            t = datetime.combine(t.date() + timedelta(days=1), time(start_hour), z)
            continue
        if t < day_start:
            t = day_start
        step = min(left, (day_end - t).total_seconds())
        t += timedelta(seconds=step)
        left -= step
    return t.astimezone(timezone.utc)


def next_reference(db: Session, org_id: int) -> str:
    n = (db.scalar(select(func.count()).select_from(SupportTicket).where(SupportTicket.organization_id == org_id)) or 0) + 1
    return f"SUP-{n:05d}"


def open_ticket(db: Session, org: Organization, sub: Subscription | None, *, subject: str, category: str, priority: str, body: str,
                author: str, user_id: int | None, source: str, draft: bool = False) -> SupportTicket:
    now = datetime.now(timezone.utc)
    t = SupportTicket(organization_id=org.id, reference=next_reference(db, org.id), subject=subject, category=category, priority=priority,
                      status="Draft" if draft else "Open", source=source, created_by_id=user_id, created_by_name=author)
    if not draft:
        t.sla_due_at = add_business_hours(now, PLANS[sub.plan if sub else "standard"]["support"][priority], org.timezone)
    db.add(t)
    db.flush()
    db.add(SupportMessage(organization_id=org.id, ticket_id=t.id, author_kind="client", author_name=author, body=body))
    if not draft:
        notify_staff(db, org, t, body)
    return t


def submit_draft(db: Session, org: Organization, sub: Subscription | None, t: SupportTicket, by: str) -> None:
    t.status = "Open"
    t.created_at = datetime.now(timezone.utc)
    t.sla_due_at = add_business_hours(t.created_at, PLANS[sub.plan if sub else "standard"]["support"][t.priority], org.timezone)
    db.add(SupportMessage(organization_id=org.id, ticket_id=t.id, author_kind="system", author_name="Portal", body=f"Submitted by {by}."))
    notify_staff(db, org, t, "")


def notify_staff(db: Session, org: Organization, t: SupportTicket, body: str) -> None:
    internal = db.scalar(select(Organization).where(Organization.kind == "internal"))
    to = list(settings.notify_to) + (internal.notify_emails if internal else [])
    mailer.enqueue(db, to=to, kind="support.new", organization_id=org.id, subject=f"[{t.priority}] {org.name}: {t.subject} ({t.reference})",
                   body=f"New support ticket from {t.created_by_name} at {org.name}.\nDue for first response: {t.sla_due_at:%d %b %Y %H:%M} UTC\n\n{body}\n\n"
                        f"{settings.site_url.rstrip('/')}/admin/support\n")


def sla_state(t: SupportTicket, now: datetime) -> str:
    if t.status in ("Draft", "Resolved", "Closed") or not t.sla_due_at:
        return "–"
    due = t.sla_due_at if t.sla_due_at.tzinfo else t.sla_due_at.replace(tzinfo=timezone.utc)
    if t.first_response_at:
        fr = t.first_response_at if t.first_response_at.tzinfo else t.first_response_at.replace(tzinfo=timezone.utc)
        return "Responded late" if fr > due else "Responded on time"
    if now > due:
        return "Breached"
    return "Due soon" if (due - now) <= timedelta(hours=2) else "On track"


# ------------------------------------------------------------------------------------------------ API keys (MCP)
def new_key() -> tuple[str, str, str]:
    prefix = secrets.token_hex(4)
    secret = secrets.token_urlsafe(32)
    return f"sqb_{prefix}_{secret}", prefix, key_digest(secret)


def key_digest(secret: str) -> str:
    return hmac.new(settings.secret_key.encode(), f"mcp-key:{secret}".encode(), hashlib.sha256).hexdigest()


def find_key(db: Session, raw: str) -> ApiKey | None:
    m = re.fullmatch(r"sqb_([0-9a-f]{8})_([A-Za-z0-9_-]{20,80})", raw or "")
    if not m:
        return None
    key = db.scalar(select(ApiKey).where(ApiKey.prefix == m.group(1)))
    if not key or key.revoked_at or not hmac.compare_digest(key.key_hash, key_digest(m.group(2))):
        return None
    return key
