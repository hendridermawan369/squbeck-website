"""Client Portal API (/api/v1/portal). Every route except sign-in and invitation acceptance runs on a database session
bound to the signed-in user's organization. Roles: viewer (read), manager (dashboards, reports, workflows, tickets),
owner (team and API keys as well). A suspended subscription makes the workspace read-only; support stays open.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import mailer
from ..config import settings
from ..database import get_db
from ..models import ApiKey, ClientUser, LoginAttempt, Organization, ReportRun, SavedView, Subscription, SubscriptionEvent, SupportMessage, SupportTicket
from ..modules.builder import query as Q
from ..modules.builder import workflow as wf
from ..modules.reportpilot import render
from ..modules.saas import core as S
from ..passwords import hash_password, verify_password
from ..portal_auth import COOKIE, RANK, SESSION_MAX_AGE, ClientCtx, current_client, issue, role
from ..security import client_fingerprint, same_origin
from . import studio

router = APIRouter(prefix="/api/v1/portal", tags=["portal"])
_DUMMY = "scrypt$16384$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
VIEW_KINDS = ("dashboard", "report", "workflow")
MAX_VIEWS = 50


def strong(pw: str) -> str:
    if len(pw) < 12 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise ValueError("Use at least 12 characters with letters and digits.")
    return pw


# ------------------------------------------------------------------------------------------------ sign-in
class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str = Field(min_length=1, max_length=48)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db), _=Depends(same_origin)):
    ip = client_fingerprint(request)
    since = datetime.now(timezone.utc) - timedelta(minutes=15)
    fails = db.scalar(select(func.count()).select_from(LoginAttempt).where(LoginAttempt.ip_hash == ip, LoginAttempt.success.is_(False),
                                                                           LoginAttempt.created_at >= since))
    if fails >= settings.login_limit_per_15min:
        raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
    org = db.scalar(select(Organization).where(Organization.slug == body.workspace.strip().lower(), Organization.kind == "client"))
    email = body.email.strip().lower()
    user = db.scalar(select(ClientUser).where(ClientUser.organization_id == org.id, ClientUser.email == email)) if org else None
    ok = verify_password(body.password, user.password_hash if user and user.password_hash else _DUMMY) and bool(user and user.is_active and org.is_active)
    db.add(LoginAttempt(email=f"portal:{email}"[:254], ip_hash=ip, success=ok))
    if not ok:
        db.commit()
        raise HTTPException(401, "Workspace, email or password is incorrect.")
    sub = db.scalar(select(Subscription).where(Subscription.organization_id == org.id))
    if not sub or sub.status not in S.PORTAL_OPEN:
        db.commit()
        raise HTTPException(403, "This workspace is not active. Contact SQUBECK to reactivate it.")
    user.last_login_at = datetime.now(timezone.utc)
    S.audit(db, "portal.login", "client_user", user.id, organization_id=org.id)
    db.commit()
    token, csrf = issue(user)
    response.set_cookie(COOKIE, token, max_age=SESSION_MAX_AGE, httponly=True, secure=settings.secure_cookies, samesite="strict", path="/")
    return {"ok": True, "csrf": csrf}


@router.post("/auth/logout")
def logout(response: Response, ctx: ClientCtx = Depends(current_client)):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


class AcceptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=100)
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(max_length=200)

    @field_validator("password")
    @classmethod
    def _pw(cls, v):
        return strong(v)


@router.get("/invite/{token}")
def invite_info(token: str, db: Session = Depends(get_db)):
    user = db.scalar(select(ClientUser).where(ClientUser.invite_hash == S.invite_hash(token)))
    if not user or not user.invite_expires_at or user.invite_expires_at.replace(tzinfo=user.invite_expires_at.tzinfo or timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(404, "This invitation link is invalid or has expired. Ask your workspace owner for a new one.")
    org = db.get(Organization, user.organization_id)
    return {"workspace": org.slug, "organization": org.name, "email": user.email, "name": user.name, "role": user.role}


@router.post("/invite/accept")
def accept(body: AcceptIn, db: Session = Depends(get_db), _=Depends(same_origin)):
    user = db.scalar(select(ClientUser).where(ClientUser.invite_hash == S.invite_hash(body.token)))
    if not user or not user.invite_expires_at or user.invite_expires_at.replace(tzinfo=user.invite_expires_at.tzinfo or timezone.utc) < datetime.now(timezone.utc):
        raise HTTPException(404, "This invitation link is invalid or has expired.")
    user.name, user.password_hash, user.invite_hash, user.invite_expires_at = body.name.strip(), hash_password(body.password), None, None
    org = db.get(Organization, user.organization_id)
    S.audit(db, "portal.invite_accepted", "client_user", user.id, organization_id=org.id)
    db.commit()
    return {"workspace": org.slug, "email": user.email}


# ------------------------------------------------------------------------------------------------ me / overview
def sub_out(sub: Subscription) -> dict:
    p = S.PLANS[sub.plan]
    return {"plan": sub.plan, "plan_name": p["name"], "summary": p["summary"], "status": sub.status, "seats": sub.seats, "started_on": sub.started_on.isoformat(),
            "renews_on": sub.renews_on.isoformat(), "billing_email": sub.billing_email, "support_hours": p["support"], "mcp": p["mcp"],
            "read_only": sub.status not in S.PORTAL_WRITE}


@router.get("/me")
def me(request: Request, ctx: ClientCtx = Depends(current_client)):
    return {"user": {"id": ctx.user.id, "name": ctx.user.name, "email": ctx.user.email, "role": ctx.user.role},
            "organization": {"name": ctx.org.name, "slug": ctx.org.slug, "timezone": ctx.org.timezone, "currency": ctx.org.currency},
            "subscription": sub_out(ctx.sub), "csrf": request.state.csrf, "can": {k: RANK[ctx.user.role] >= RANK[v] for k, v in
                                                                                    (("edit", "manager"), ("team", "owner"), ("keys", "owner"))}}


@router.get("/overview")
def overview(ctx: ClientCtx = Depends(current_client)):
    db = ctx.db
    now = datetime.now(timezone.utc)
    tickets = db.scalars(select(SupportTicket).order_by(SupportTicket.created_at.desc())).all()
    used = db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.is_active.is_(True)))
    views = db.execute(select(SavedView.kind, func.count()).group_by(SavedView.kind)).all()
    reports = db.scalar(select(func.count()).select_from(ReportRun)) or 0
    return {"subscription": sub_out(ctx.sub), "seats_used": used, "views": dict(views), "reports": reports,
            "tickets": {"open": sum(t.status in ("Open", "In progress", "Waiting on client") for t in tickets), "draft": sum(t.status == "Draft" for t in tickets),
                        "waiting_on_you": sum(t.status == "Waiting on client" for t in tickets)},
            "recent_tickets": [ticket_out(t, now) for t in tickets[:5]]}


# ------------------------------------------------------------------------------------------------ saved views
class ViewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern="^(dashboard|report|workflow)$")
    name: str = Field(min_length=2, max_length=80)
    definition: dict


def check_definition(kind: str, d: dict) -> dict:
    """Validate a saved definition exactly as the Studio engine will run it. Raises Q.QueryError / wf.WorkflowError."""
    if kind == "dashboard":
        widgets = d.get("widgets")
        if not isinstance(widgets, list) or not 1 <= len(widgets) <= 12:
            raise Q.QueryError(["A dashboard needs 1–12 widgets."])
        clean = []
        for i, w in enumerate(widgets, 1):
            if w.get("type") not in ("kpi", "bar", "hbar", "line", "table") or not str(w.get("title") or "").strip():
                raise Q.QueryError([f"Widget {i}: choose a type and a title."])
            Q.aggregate(w.get("spec") or {}, studio.rows_for)
            clean.append({"id": str(w.get("id") or f"w{i}")[:12], "title": str(w["title"])[:80], "type": w["type"], "width": 2 if w.get("width") == 2 else 1, "spec": w["spec"]})
        return {"widgets": clean}
    if kind == "report":
        Q.report(d.get("spec") or {}, studio.rows_for, size=5)
        return {"spec": d["spec"]}
    return wf.validate(d)


def view_out(v: SavedView) -> dict:
    return {"id": v.id, "kind": v.kind, "name": v.name, "definition": v.definition, "updated_at": v.updated_at.isoformat() if v.updated_at else None}


def invalid(errors: list[str]) -> JSONResponse:
    return studio.invalid(errors)


@router.get("/views")
def list_views(kind: str | None = Query(None, pattern="^(dashboard|report|workflow)$"), ctx: ClientCtx = Depends(current_client)):
    q = select(SavedView).order_by(SavedView.kind, SavedView.name)
    if kind:
        q = q.where(SavedView.kind == kind)
    return {"items": [view_out(v) for v in ctx.db.scalars(q).all()]}


@router.post("/views", status_code=201)
def create_view(body: ViewIn, ctx: ClientCtx = Depends(role("manager", write=True))):
    try:
        definition = check_definition(body.kind, body.definition)
    except (Q.QueryError, wf.WorkflowError) as e:
        return invalid(e.errors)
    if (ctx.db.scalar(select(func.count()).select_from(SavedView)) or 0) >= MAX_VIEWS:
        raise HTTPException(409, f"At most {MAX_VIEWS} saved views per workspace.")
    v = SavedView(kind=body.kind, name=body.name.strip(), definition=definition, created_by_id=ctx.user.id)
    ctx.db.add(v)
    ctx.db.flush()
    S.audit(ctx.db, "portal.view_create", "saved_view", v.id, organization_id=ctx.org.id, user=ctx.user.id, kind=body.kind)
    ctx.db.commit()
    return view_out(v)


def _view(ctx: ClientCtx, vid: int) -> SavedView:
    v = ctx.db.scalar(select(SavedView).where(SavedView.id == vid))
    if not v:
        raise HTTPException(404, "Saved view not found.")
    return v


@router.put("/views/{vid}")
def update_view(vid: int, body: ViewIn, ctx: ClientCtx = Depends(role("manager", write=True))):
    v = _view(ctx, vid)
    if body.kind != v.kind:
        raise HTTPException(422, "A saved view cannot change its kind.")
    try:
        v.definition = check_definition(body.kind, body.definition)
    except (Q.QueryError, wf.WorkflowError) as e:
        return invalid(e.errors)
    v.name = body.name.strip()
    S.audit(ctx.db, "portal.view_update", "saved_view", v.id, organization_id=ctx.org.id, user=ctx.user.id)
    ctx.db.commit()
    return view_out(v)


@router.delete("/views/{vid}", status_code=204)
def delete_view(vid: int, ctx: ClientCtx = Depends(role("manager", write=True))):
    v = _view(ctx, vid)
    ctx.db.delete(v)
    S.audit(ctx.db, "portal.view_delete", "saved_view", vid, organization_id=ctx.org.id, user=ctx.user.id)
    ctx.db.commit()
    return Response(status_code=204)


# Data endpoints reuse the Studio engine. Until a pilot connects the organization's own systems, sources are the
# synthetic demo sources; the portal says so on every data view.
@router.get("/studio/schema")
def p_schema(ctx: ClientCtx = Depends(current_client)):
    return studio.schema()


@router.post("/studio/query")
def p_query(body: studio.QueryIn, ctx: ClientCtx = Depends(current_client)):
    return studio.run_query(body)


@router.post("/studio/report")
def p_report(body: studio.ReportIn, ctx: ClientCtx = Depends(current_client)):
    return studio.run_report(body)


@router.post("/studio/report.xlsx")
def p_xlsx(body: studio.ExportIn, ctx: ClientCtx = Depends(current_client)):
    S.audit(ctx.db, "portal.export", "report", body.title, organization_id=ctx.org.id, user=ctx.user.id, format="xlsx")
    ctx.db.commit()
    return studio.report_xlsx(body)


@router.post("/studio/report.csv")
def p_csv(body: studio.ExportIn, ctx: ClientCtx = Depends(current_client)):
    S.audit(ctx.db, "portal.export", "report", body.title, organization_id=ctx.org.id, user=ctx.user.id, format="csv")
    ctx.db.commit()
    return studio.report_csv(body)


@router.post("/studio/workflow/simulate")
def p_simulate(body: studio.WorkflowIn, ctx: ClientCtx = Depends(current_client)):
    return studio.workflow_simulate(body)


@router.post("/studio/narrative")
def p_narrative(body: studio.NarrativeIn, ctx: ClientCtx = Depends(current_client)):
    return studio.write_narrative(body)


# ------------------------------------------------------------------------------------------------ ReportPilot reports
@router.get("/reports")
def reports(ctx: ClientCtx = Depends(current_client)):
    runs = ctx.db.scalars(select(ReportRun).order_by(ReportRun.created_at.desc()).limit(60)).all()
    return {"items": [{"id": r.id, "title": r.snapshot.get("title", r.source), "period": r.period, "version": r.version, "status": r.status,
                       "approved_at": r.approved_at.isoformat() if r.approved_at else None, "reviewer": r.reviewer, "narrative": r.narrative} for r in runs]}


@router.get("/reports/{rid}/download")
def report_download(rid: int, format: str = Query(pattern="^(pdf|xlsx|pptx)$"), ctx: ClientCtx = Depends(current_client)):
    run = ctx.db.scalar(select(ReportRun).where(ReportRun.id == rid))
    if not run:
        raise HTTPException(404, "Report not found.")
    if run.status != "Approved":
        raise HTTPException(409, "Only approved reports can be downloaded in the portal.")
    S.audit(ctx.db, "portal.report_download", "report_run", rid, organization_id=ctx.org.id, user=ctx.user.id, format=format)
    ctx.db.commit()
    return Response(render.render(run, format), media_type=render.MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="{render.filename(run, format)}"'})


# ------------------------------------------------------------------------------------------------ support
def ticket_out(t: SupportTicket, now: datetime) -> dict:
    return {"id": t.id, "reference": t.reference, "subject": t.subject, "category": t.category, "priority": t.priority, "status": t.status, "source": t.source,
            "created_by": t.created_by_name, "created_at": t.created_at.isoformat(), "sla_due_at": t.sla_due_at.isoformat() if t.sla_due_at else None,
            "sla": S.sla_state(t, now), "updated_at": t.updated_at.isoformat() if t.updated_at else None}


class TicketIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=4, max_length=160)
    category: str
    priority: str = Field(pattern="^P[123]$")
    body: str = Field(min_length=10, max_length=5000)

    @field_validator("category")
    @classmethod
    def _cat(cls, v):
        if v not in S.TICKET_CATEGORIES:
            raise ValueError("Choose a category.")
        return v


@router.get("/tickets")
def tickets(status: str | None = None, ctx: ClientCtx = Depends(current_client)):
    q = select(SupportTicket).order_by(SupportTicket.created_at.desc())
    if status:
        q = q.where(SupportTicket.status == status)
    now = datetime.now(timezone.utc)
    return {"items": [ticket_out(t, now) for t in ctx.db.scalars(q).all()], "categories": S.TICKET_CATEGORIES, "priorities": S.TICKET_PRIORITY,
            "support_hours": S.PLANS[ctx.sub.plan]["support"]}


@router.post("/tickets", status_code=201)
def create_ticket(body: TicketIn, tasks: BackgroundTasks, ctx: ClientCtx = Depends(current_client)):
    t = S.open_ticket(ctx.db, ctx.org, ctx.sub, subject=body.subject.strip(), category=body.category, priority=body.priority, body=body.body.strip(),
                      author=ctx.user.name, user_id=ctx.user.id, source="portal")
    S.audit(ctx.db, "portal.ticket_create", "support_ticket", t.id, organization_id=ctx.org.id, user=ctx.user.id)
    ctx.db.commit()
    tasks.add_task(mailer.deliver_in_background)
    return ticket_out(t, datetime.now(timezone.utc))


def _ticket(ctx: ClientCtx, tid: int) -> SupportTicket:
    t = ctx.db.scalar(select(SupportTicket).where(SupportTicket.id == tid))
    if not t:
        raise HTTPException(404, "Ticket not found.")
    return t


@router.get("/tickets/{tid}")
def ticket(tid: int, ctx: ClientCtx = Depends(current_client)):
    t = _ticket(ctx, tid)
    msgs = ctx.db.scalars(select(SupportMessage).where(SupportMessage.ticket_id == t.id, SupportMessage.internal.is_(False)).order_by(SupportMessage.created_at)).all()
    return {**ticket_out(t, datetime.now(timezone.utc)), "messages": [{"author": m.author_name, "kind": m.author_kind, "body": m.body, "at": m.created_at.isoformat()} for m in msgs]}


class MessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=5000)


@router.post("/tickets/{tid}/messages", status_code=201)
def reply(tid: int, body: MessageIn, ctx: ClientCtx = Depends(current_client)):
    t = _ticket(ctx, tid)
    if t.status in ("Closed", "Draft"):
        raise HTTPException(409, "Submit the draft first." if t.status == "Draft" else "This ticket is closed. Open a new one.")
    ctx.db.add(SupportMessage(ticket_id=t.id, author_kind="client", author_name=ctx.user.name, body=body.body.strip()))
    if t.status in ("Waiting on client", "Resolved"):
        t.status = "Open" if t.status == "Resolved" else "In progress"
    t.updated_at = datetime.now(timezone.utc)
    ctx.db.commit()
    return {"ok": True}


@router.post("/tickets/{tid}/submit")
def submit(tid: int, tasks: BackgroundTasks, ctx: ClientCtx = Depends(role("manager"))):
    t = _ticket(ctx, tid)
    if t.status != "Draft":
        raise HTTPException(409, "Only drafts can be submitted.")
    S.submit_draft(ctx.db, ctx.org, ctx.sub, t, ctx.user.name)
    S.audit(ctx.db, "portal.ticket_submit", "support_ticket", t.id, organization_id=ctx.org.id, user=ctx.user.id)
    ctx.db.commit()
    tasks.add_task(mailer.deliver_in_background)
    return ticket_out(t, datetime.now(timezone.utc))


@router.post("/tickets/{tid}/close")
def close_ticket(tid: int, ctx: ClientCtx = Depends(current_client)):
    t = _ticket(ctx, tid)
    if t.status == "Draft":
        ctx.db.delete(t)
        ctx.db.commit()
        return {"deleted": True}
    t.status = "Closed"
    t.resolved_at = t.resolved_at or datetime.now(timezone.utc)
    ctx.db.add(SupportMessage(ticket_id=t.id, author_kind="system", author_name="Portal", body=f"Closed by {ctx.user.name}."))
    ctx.db.commit()
    return ticket_out(t, datetime.now(timezone.utc))


# ------------------------------------------------------------------------------------------------ team (owner)
class InviteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    name: str = Field(min_length=2, max_length=120)
    role: str = Field(pattern="^(owner|manager|viewer)$")

    @field_validator("email")
    @classmethod
    def _e(cls, v):
        v = v.strip().lower()
        if not mailer.valid_address(v):
            raise ValueError("Enter a valid email address.")
        return v


def user_out(u: ClientUser) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.is_active, "invited": bool(u.invite_hash and not u.password_hash),
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


@router.get("/team")
def team(ctx: ClientCtx = Depends(role("owner"))):
    users = ctx.db.scalars(select(ClientUser).order_by(ClientUser.name)).all()
    return {"items": [user_out(u) for u in users], "seats": ctx.sub.seats, "used": sum(u.is_active for u in users)}


@router.post("/team", status_code=201)
def invite(body: InviteIn, tasks: BackgroundTasks, ctx: ClientCtx = Depends(role("owner", write=True))):
    used = ctx.db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.is_active.is_(True)))
    if used >= ctx.sub.seats:
        raise HTTPException(409, f"All {ctx.sub.seats} seats are in use. Deactivate a user or ask SQUBECK for more seats.")
    if ctx.db.scalar(select(ClientUser.id).where(ClientUser.email == body.email)):
        raise HTTPException(409, "This person is already in the workspace.")
    u = ClientUser(email=body.email, name=body.name.strip(), role=body.role)
    ctx.db.add(u)
    ctx.db.flush()
    S.send_invite(ctx.db, ctx.org, u, ctx.user.name)
    S.audit(ctx.db, "portal.user_invite", "client_user", u.id, organization_id=ctx.org.id, user=ctx.user.id, role=body.role)
    ctx.db.commit()
    tasks.add_task(mailer.deliver_in_background)
    return user_out(u)


class MemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str | None = Field(None, pattern="^(owner|manager|viewer)$")
    active: bool | None = None


@router.patch("/team/{uid}")
def update_member(uid: int, body: MemberIn, ctx: ClientCtx = Depends(role("owner", write=True))):
    u = ctx.db.scalar(select(ClientUser).where(ClientUser.id == uid))
    if not u:
        raise HTTPException(404, "User not found.")
    owners = ctx.db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.role == "owner", ClientUser.is_active.is_(True)))
    losing_owner = u.role == "owner" and u.is_active and ((body.role and body.role != "owner") or body.active is False)
    if losing_owner and owners <= 1:
        raise HTTPException(409, "A workspace needs at least one active owner.")
    if body.active is True and not u.is_active:
        used = ctx.db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.is_active.is_(True)))
        if used >= ctx.sub.seats:
            raise HTTPException(409, f"All {ctx.sub.seats} seats are in use.")
    if body.role:
        u.role = body.role
    if body.active is not None:
        u.is_active = body.active
    S.audit(ctx.db, "portal.user_update", "client_user", u.id, organization_id=ctx.org.id, user=ctx.user.id, role=u.role, active=u.is_active)
    ctx.db.commit()
    return user_out(u)


@router.post("/team/{uid}/resend")
def resend(uid: int, tasks: BackgroundTasks, ctx: ClientCtx = Depends(role("owner", write=True))):
    u = ctx.db.scalar(select(ClientUser).where(ClientUser.id == uid))
    if not u or not u.is_active:
        raise HTTPException(404, "User not found.")
    S.send_invite(ctx.db, ctx.org, u, ctx.user.name)
    ctx.db.commit()
    tasks.add_task(mailer.deliver_in_background)
    return {"ok": True}


# ------------------------------------------------------------------------------------------------ API keys for MCP (owner)
class KeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=2, max_length=80)
    scopes: list[str] = Field(default_factory=lambda: ["read"])

    @field_validator("scopes")
    @classmethod
    def _s(cls, v):
        v = sorted(set(v) | {"read"})
        if any(s not in S.SCOPES for s in v):
            raise ValueError("Unknown scope.")
        return v


def key_out(k: ApiKey) -> dict:
    return {"id": k.id, "name": k.name, "prefix": k.prefix, "scopes": k.scopes, "created_at": k.created_at.isoformat(),
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None, "revoked": bool(k.revoked_at)}


@router.get("/keys")
def keys(ctx: ClientCtx = Depends(role("owner"))):
    return {"items": [key_out(k) for k in ctx.db.scalars(select(ApiKey).order_by(ApiKey.created_at.desc())).all()], "scopes": S.SCOPES,
            "endpoint": settings.site_url.rstrip("/") + "/mcp", "enabled": S.PLANS[ctx.sub.plan]["mcp"]}


@router.post("/keys", status_code=201)
def create_key(body: KeyIn, ctx: ClientCtx = Depends(role("owner", write=True))):
    if not S.PLANS[ctx.sub.plan]["mcp"]:
        raise HTTPException(409, "MCP access is not part of the current plan.")
    if (ctx.db.scalar(select(func.count()).select_from(ApiKey).where(ApiKey.revoked_at.is_(None))) or 0) >= 5:
        raise HTTPException(409, "At most 5 active keys. Revoke one first.")
    raw, prefix, digest = S.new_key()
    k = ApiKey(name=body.name.strip(), prefix=prefix, key_hash=digest, scopes=body.scopes, created_by_id=ctx.user.id)
    ctx.db.add(k)
    ctx.db.flush()
    S.audit(ctx.db, "portal.key_create", "api_key", k.id, organization_id=ctx.org.id, user=ctx.user.id, scopes=body.scopes)
    ctx.db.commit()
    return {**key_out(k), "key": raw}


@router.delete("/keys/{kid}")
def revoke_key(kid: int, ctx: ClientCtx = Depends(role("owner"))):
    k = ctx.db.scalar(select(ApiKey).where(ApiKey.id == kid))
    if not k:
        raise HTTPException(404, "Key not found.")
    k.revoked_at = k.revoked_at or datetime.now(timezone.utc)
    S.audit(ctx.db, "portal.key_revoke", "api_key", k.id, organization_id=ctx.org.id, user=ctx.user.id)
    ctx.db.commit()
    return key_out(k)


# ------------------------------------------------------------------------------------------------ subscription
@router.get("/subscription")
def subscription(ctx: ClientCtx = Depends(current_client)):
    events = ctx.db.scalars(select(SubscriptionEvent).order_by(SubscriptionEvent.created_at.desc()).limit(30)).all()
    used = ctx.db.scalar(select(func.count()).select_from(ClientUser).where(ClientUser.is_active.is_(True)))
    return {**sub_out(ctx.sub), "seats_used": used, "plans": {k: {"name": v["name"], "seats": v["seats"], "summary": v["summary"], "support": v["support"], "mcp": v["mcp"]}
                                                             for k, v in S.PLANS.items()},
            "events": [{"action": e.action, "from": e.from_status, "to": e.to_status, "actor": e.actor if e.actor == "cron" else "SQUBECK",
                        "at": e.created_at.isoformat()} for e in events]}
