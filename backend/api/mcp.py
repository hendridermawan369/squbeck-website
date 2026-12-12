"""Model Context Protocol endpoint (/mcp), Streamable HTTP transport, JSON responses only (no server-initiated stream).

Who can call it: an AI client holding an API key that a workspace owner created in the Client Portal (Bearer token).
What it can do: read the workspace's saved dashboards, reports and workflows, its support tickets and subscription,
and query the (synthetic) data sources; with the ``tickets:draft`` scope it can also DRAFT a support ticket, which a
manager must submit in the portal. It cannot approve, delete or change anything else. Every call is written to the audit
log with the key prefix and is limited to 120 calls per minute per key.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import ApiKey, AuditLog, Organization, ReportRun, SavedView, Subscription, SupportTicket
from ..modules.builder import query as Q
from ..modules.builder import workflow as wf
from ..modules.saas import core as S
from ..tenancy import bind_tenant
from . import studio

router = APIRouter(tags=["mcp"])
PROTOCOL = "2025-06-18"
SUPPORTED = {"2025-06-18", "2025-03-26"}
RATE_PER_MIN = 120


def _schema(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


TOOLS = [
    {"name": "list_data_sources", "title": "List data sources", "description": "Data sources and their fields that query_data can use. Sources are synthetic until a pilot connects the workspace's own systems.",
     "inputSchema": _schema({}), "annotations": {"readOnlyHint": True}},
    {"name": "query_data", "title": "Query data", "description": "Aggregate one data source: measures (field + sum/avg/min/max/count/count_distinct), up to 2 group-by fields, a time grain for date fields, filters (eq, neq, in, contains, gt, gte, lt, lte).",
     "inputSchema": _schema({"source": {"type": "string"}, "measures": {"type": "array", "items": {"type": "object"}}, "group_by": {"type": "array", "items": {"type": "string"}},
                             "grain": {"type": "string", "enum": list(Q.GRAINS)}, "filters": {"type": "array", "items": {"type": "object"}}, "limit": {"type": "integer", "minimum": 1, "maximum": 100}},
                            ["source"]), "annotations": {"readOnlyHint": True}},
    {"name": "list_saved_views", "title": "List saved views", "description": "Dashboards, reports and approval workflows saved in the workspace.",
     "inputSchema": _schema({"kind": {"type": "string", "enum": ["dashboard", "report", "workflow"]}}), "annotations": {"readOnlyHint": True}},
    {"name": "run_saved_view", "title": "Run a saved view", "description": "Run a saved dashboard (figures per widget), report (first 50 rows and totals) or workflow (route simulation).",
     "inputSchema": _schema({"id": {"type": "integer"}}, ["id"]), "annotations": {"readOnlyHint": True}},
    {"name": "list_reports", "title": "List monthly reports", "description": "ReportPilot monthly reports for the workspace with status and the approved summary.",
     "inputSchema": _schema({}), "annotations": {"readOnlyHint": True}},
    {"name": "list_support_tickets", "title": "List support tickets", "description": "Support tickets with status and response-time state.",
     "inputSchema": _schema({"status": {"type": "string"}}), "annotations": {"readOnlyHint": True}},
    {"name": "get_subscription", "title": "Subscription", "description": "Plan, status, seats and renewal date of the workspace.",
     "inputSchema": _schema({}), "annotations": {"readOnlyHint": True}},
    {"name": "draft_support_ticket", "title": "Draft a support ticket", "description": "Create a DRAFT support ticket. Nothing is sent to SQUBECK until a workspace manager reviews and submits it in the Client Portal. Needs the tickets:draft scope.",
     "inputSchema": _schema({"subject": {"type": "string", "minLength": 4, "maxLength": 160}, "body": {"type": "string", "minLength": 10, "maxLength": 5000},
                             "priority": {"type": "string", "enum": ["P1", "P2", "P3"]}, "category": {"type": "string", "enum": S.TICKET_CATEGORIES}}, ["subject", "body"]),
     "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False}},
]
PROMPTS = [{"name": "monthly_review", "title": "Monthly review", "description": "Review this month's figures from the saved dashboards and draft questions for the next operations meeting.",
            "arguments": [{"name": "focus", "description": "Optional area to focus on, e.g. receivables", "required": False}]}]


class RpcError(Exception):
    def __init__(self, code: int, message: str):
        self.code, self.message = code, message


def _err(id_, code, message, status=200):
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}, status_code=status)


def _text(obj: Any) -> dict:
    obj = json.loads(json.dumps(obj, ensure_ascii=False, default=str))
    return {"content": [{"type": "text", "text": json.dumps(obj, ensure_ascii=False, default=str)}], "structuredContent": obj if isinstance(obj, dict) else {"items": obj}, "isError": False}


def _tool_error(msg: str) -> dict:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


def run_view(v: SavedView) -> dict:
    d = v.definition
    if v.kind == "dashboard":
        out = []
        for w in d.get("widgets", []):
            try:
                r = Q.aggregate(w["spec"], studio.rows_for)
                out.append({"title": w["title"], "type": w["type"], "columns": r["columns"], "rows": r["rows"][:25], "totals": r["totals"]})
            except Q.QueryError as e:
                out.append({"title": w["title"], "error": e.errors})
        return {"name": v.name, "kind": "dashboard", "widgets": out}
    if v.kind == "report":
        r = Q.report(d["spec"], studio.rows_for, size=50)
        return {"name": v.name, "kind": "report", "columns": r["columns"], "rows": r["rows"], "total_rows": r["total"], "grand_totals": r["grand"]}
    sim = wf.simulate(wf.validate(d), studio.samples(d["document"]))
    return {"name": v.name, "kind": "workflow", "steps": sim["steps"], "paths": sim["paths"], "warnings": sim["warnings"]}


def call_tool(db: Session, key: ApiKey, org: Organization, sub: Subscription, name: str, args: dict) -> dict:
    now = datetime.now(timezone.utc)
    if name == "list_data_sources":
        return _text(Q.schema()["sources"])
    if name == "query_data":
        try:
            spec = {k: v for k, v in args.items() if k in ("source", "measures", "group_by", "grain", "filters", "limit", "sort")}
            spec["limit"] = min(int(spec.get("limit") or 50), 100)
            return _text(Q.aggregate(spec, studio.rows_for))
        except Q.QueryError as e:
            return _tool_error("Invalid query: " + "; ".join(e.errors))
    if name == "list_saved_views":
        q = select(SavedView).order_by(SavedView.kind, SavedView.name)
        if args.get("kind"):
            q = q.where(SavedView.kind == args["kind"])
        return _text([{"id": v.id, "kind": v.kind, "name": v.name, "updated_at": v.updated_at} for v in db.scalars(q).all()])
    if name == "run_saved_view":
        v = db.scalar(select(SavedView).where(SavedView.id == int(args.get("id") or 0)))
        if not v:
            return _tool_error("No saved view with that id in this workspace.")
        return _text(run_view(v))
    if name == "list_reports":
        runs = db.scalars(select(ReportRun).order_by(ReportRun.created_at.desc()).limit(24)).all()
        return _text([{"id": r.id, "title": r.snapshot.get("title", r.source), "period": r.period, "version": r.version, "status": r.status,
                       "summary": r.narrative if r.status == "Approved" else None} for r in runs])
    if name == "list_support_tickets":
        q = select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(50)
        if args.get("status"):
            q = q.where(SupportTicket.status == args["status"])
        return _text([{"reference": t.reference, "subject": t.subject, "priority": t.priority, "status": t.status, "sla": S.sla_state(t, now),
                       "created_at": t.created_at} for t in db.scalars(q).all()])
    if name == "get_subscription":
        return _text({"plan": S.PLANS[sub.plan]["name"], "status": sub.status, "seats": sub.seats, "renews_on": sub.renews_on})
    if name == "draft_support_ticket":
        if "tickets:draft" not in (key.scopes or []):
            return _tool_error("This key does not have the tickets:draft scope.")
        if sub.status not in S.PORTAL_WRITE:
            return _tool_error("The workspace is read-only.")
        subject, body = str(args.get("subject") or "").strip(), str(args.get("body") or "").strip()
        prio, cat = args.get("priority") or "P3", args.get("category") or "Question"
        if not (4 <= len(subject) <= 160 and 10 <= len(body) <= 5000) or prio not in S.TICKET_PRIORITY or cat not in S.TICKET_CATEGORIES:
            return _tool_error("Give a subject (4–160 characters), a body (10–5000), a priority P1–P3 and a listed category.")
        if (db.scalar(select(func.count()).select_from(SupportTicket).where(SupportTicket.status == "Draft")) or 0) >= 20:
            return _tool_error("There are already 20 drafts waiting for review in the portal.")
        t = S.open_ticket(db, org, sub, subject=subject, category=cat, priority=prio, body=body, author=f"AI client ({key.name})", user_id=None,
                          source="mcp", draft=True)
        return _text({"reference": t.reference, "status": "Draft", "next": "A workspace manager must review and submit it in the Client Portal."})
    raise RpcError(-32602, f"Unknown tool: {name}")


@router.get("/mcp", include_in_schema=False)
def mcp_get():
    return Response(status_code=405, headers={"Allow": "POST"})


@router.post("/mcp", include_in_schema=False)
async def mcp(request: Request, db: Session = Depends(get_db)):
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != settings.site_url.rstrip("/"):
        return _err(None, -32600, "Origin not allowed.", 403)
    auth = request.headers.get("authorization", "")
    key = S.find_key(db, auth[7:].strip() if auth.lower().startswith("bearer ") else "")
    if not key:
        return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Missing or invalid API key."}}, status_code=401,
                            headers={"WWW-Authenticate": 'Bearer realm="squbeck-mcp"'})
    org = db.get(Organization, key.organization_id)
    sub = db.scalar(select(Subscription).where(Subscription.organization_id == key.organization_id))
    if not org or not org.is_active or not sub or sub.status not in S.MCP_OPEN or not S.PLANS[sub.plan]["mcp"]:
        return _err(None, -32002, "MCP access is not active for this workspace.", 403)
    since = datetime.now(timezone.utc) - timedelta(minutes=1)
    calls = db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity == "mcp", AuditLog.entity_id == key.prefix, AuditLog.created_at >= since))
    if calls >= RATE_PER_MIN:
        return _err(None, -32003, "Rate limit: 120 calls per minute per key.", 429)
    try:
        msg = json.loads(await request.body())
    except ValueError:
        return _err(None, -32700, "Parse error.", 400)
    if isinstance(msg, list):
        return _err(None, -32600, "Batches are not supported.", 400)
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _err(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request.", 400)
    method, mid, params = msg["method"], msg.get("id"), msg.get("params") or {}
    bind_tenant(db, org.id)
    key.last_used_at = datetime.now(timezone.utc)
    tool = params.get("name") if method == "tools/call" else None
    db.add(AuditLog(action=f"mcp.{method}" + (f":{tool}" if tool else ""), entity="mcp", entity_id=key.prefix,
                    detail={"organization_id": org.id, "key": key.name, "args": list((params.get("arguments") or {}).keys()) if tool else []}))
    if "id" not in msg:  # notification: acknowledge, no body
        db.commit()
        return Response(status_code=202)
    try:
        if method == "initialize":
            v = params.get("protocolVersion")
            result = {"protocolVersion": v if v in SUPPORTED else PROTOCOL, "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False},
                                                                                                "prompts": {"listChanged": False}},
                      "serverInfo": {"name": "squbeck", "title": f"SQUBECK · {org.name}", "version": "1.0.0"},
                      "instructions": "Read-only access to this workspace's dashboards, reports, workflows, tickets and subscription. Data sources are synthetic "
                                      "until a pilot connects the workspace's systems. draft_support_ticket only creates a draft for a person to submit."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [t for t in TOOLS if t["name"] != "draft_support_ticket" or "tickets:draft" in (key.scopes or [])]}
        elif method == "tools/call":
            if not isinstance(params.get("arguments", {}), dict):
                raise RpcError(-32602, "arguments must be an object.")
            result = call_tool(db, key, org, sub, str(tool), params.get("arguments") or {})
        elif method == "resources/list":
            result = {"resources": [{"uri": f"sqb://views/{v.id}", "name": v.name, "description": f"Saved {v.kind}", "mimeType": "application/json"}
                                    for v in db.scalars(select(SavedView).order_by(SavedView.name)).all()]}
        elif method == "resources/read":
            uri = str(params.get("uri") or "")
            v = db.scalar(select(SavedView).where(SavedView.id == int(uri.rsplit("/", 1)[-1]))) if uri.startswith("sqb://views/") and uri.rsplit("/", 1)[-1].isdigit() else None
            if not v:
                raise RpcError(-32002, "Resource not found.")
            result = {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(run_view(v), default=str)}]}
        elif method == "prompts/list":
            result = {"prompts": PROMPTS}
        elif method == "prompts/get":
            if params.get("name") != "monthly_review":
                raise RpcError(-32602, "Unknown prompt.")
            focus = str((params.get("arguments") or {}).get("focus") or "").strip()[:80]
            result = {"description": PROMPTS[0]["description"], "messages": [{"role": "user", "content": {"type": "text", "text":
                      "Use list_saved_views and run_saved_view to read this workspace's dashboards. Summarise what changed this month using only the figures "
                      "returned, mark anything you could not verify, and list three questions for the operations meeting" + (f", focusing on {focus}" if focus else "") + "."}}]}
        else:
            raise RpcError(-32601, f"Method not found: {method}")
    except RpcError as e:
        db.commit()
        return _err(mid, e.code, e.message)
    db.commit()
    return JSONResponse({"jsonrpc": "2.0", "id": mid, "result": result})
