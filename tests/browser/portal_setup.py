"""Create (or refresh) a test client workspace with synthetic content, through the public HTTP API only.

    python tests/browser/portal_setup.py http://127.0.0.1:8000 admin@squbeck.local /tmp/admin_pw.txt

Used by flows.py and capture.py. Idempotent: running it again resets the owner's password through a fresh invitation
and adds nothing twice. Prints the workspace, owner email and password as JSON. Synthetic data only.
"""
import json
import sys
from pathlib import Path

import requests

WS, OWNER, PASSWORD = "northwind", "olivia.owner@northwind.example", "portal-demo-2026"


def _local(session: requests.Session) -> None:
    """Production mode sets Secure cookies; browsers send them to localhost over http, requests does not."""
    if "://127.0.0.1" in session.base or "://localhost" in session.base:
        for c in session.cookies:
            c.secure = False


def setup(base: str, admin_email: str, admin_password: str) -> dict:
    base = base.rstrip("/")
    a = requests.Session()
    a.base = base
    r = a.post(f"{base}/api/v1/auth/login", json={"email": admin_email, "password": admin_password}, timeout=30)
    r.raise_for_status()
    _local(a)
    a.headers["X-CSRF-Token"] = r.json()["csrf"]
    tenants = a.get(f"{base}/api/v1/admin/tenants", timeout=30).json()["items"]
    t = next((x for x in tenants if x["slug"] == WS), None)
    if not t:
        p = a.post(f"{base}/api/v1/admin/tenants", json={"name": "Northwind Distribution", "slug": WS, "plan": "standard", "owner_name": "Olivia Owner",
                                                         "owner_email": OWNER, "timezone": "Asia/Jakarta", "currency": "USD", "branch_name": "Jakarta DC"}, timeout=30)
        p.raise_for_status()
        t, link = p.json()["tenant"], p.json()["invite_link"]
        a.post(f"{base}/api/v1/admin/tenants/{t['id']}/subscription", json={"action": "activate"}, timeout=30).raise_for_status()
    else:
        d = a.get(f"{base}/api/v1/admin/tenants/{t['id']}", timeout=30).json()
        owner = next(u for u in d["users"] if u["email"] == OWNER)
        link = a.post(f"{base}/api/v1/admin/tenants/{t['id']}/users/{owner['id']}/invite", timeout=30).json()["invite_link"]
    token = link.rsplit("/", 1)[-1]
    requests.post(f"{base}/api/v1/portal/invite/accept", json={"token": token, "name": "Olivia Owner", "password": PASSWORD}, timeout=30).raise_for_status()

    c = requests.Session()
    c.base = base
    r = c.post(f"{base}/api/v1/portal/auth/login", json={"workspace": WS, "email": OWNER, "password": PASSWORD}, timeout=30)
    r.raise_for_status()
    _local(c)
    c.headers["X-CSRF-Token"] = r.json()["csrf"]
    schema = c.get(f"{base}/api/v1/portal/studio/schema", timeout=30).json()
    views = c.get(f"{base}/api/v1/portal/views", timeout=30).json()["items"]
    if not views:
        c.post(f"{base}/api/v1/portal/views", json={"kind": "dashboard", "name": "Weekly operations", "definition": {"widgets": schema["starter"]}}, timeout=30).raise_for_status()
        c.post(f"{base}/api/v1/portal/views", json={"kind": "report", "name": "Overdue receivables by customer", "definition": {"spec": {
            "source": "receivables", "columns": ["customer", "invoice_id", "due_date", "amount"], "filters": [{"field": "status", "op": "eq", "value": "Overdue"}],
            "sort": [{"field": "amount", "dir": "desc"}], "subtotal_by": "customer"}}}, timeout=30).raise_for_status()
        c.post(f"{base}/api/v1/portal/views", json={"kind": "workflow", "name": schema["workflow"]["defaults"]["purchase_requisition"]["name"],
                                                    "definition": schema["workflow"]["defaults"]["purchase_requisition"]}, timeout=30).raise_for_status()
    tickets = c.get(f"{base}/api/v1/portal/tickets", timeout=30).json()["items"]
    if not tickets:
        t1 = c.post(f"{base}/api/v1/portal/tickets", json={"subject": "Overdue report misses partial payments", "category": "Problem", "priority": "P2",
                                                          "body": "The overdue receivables report shows the full invoice amount for customers who paid part of it."}, timeout=30).json()
        c.post(f"{base}/api/v1/portal/tickets", json={"subject": "Add a second warehouse to the dashboard", "category": "Change request", "priority": "P3",
                                                     "body": "We would like the Surabaya DC as a filter on the weekly operations dashboard."}, timeout=30).raise_for_status()
        a.post(f"{base}/api/v1/admin/support/{t1['id']}/messages", json={"body": "Thanks, reproduced. The report uses the invoice amount; we are switching it to the open balance and will confirm here.",
                                                                       "status": "In progress"}, timeout=30).raise_for_status()
    keys = c.get(f"{base}/api/v1/portal/keys", timeout=30).json()["items"]
    if not any(not k["revoked"] for k in keys):
        k = c.post(f"{base}/api/v1/portal/keys", json={"name": "Finance assistant", "scopes": ["read", "tickets:draft"]}, timeout=30).json()["key"]
        requests.post(f"{base}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "draft_support_ticket", "arguments": {
            "subject": "Question about September sales jump", "body": "The weekly dashboard shows September sales 44% above August. Is this a data issue or real growth?",
            "priority": "P3", "category": "Question"}}}, headers={"Authorization": f"Bearer {k}"}, timeout=30).raise_for_status()
    scheds = a.get(f"{base}/api/v1/admin/schedules", timeout=30).json()["items"]
    if not any(s.get("organization_id") == t["id"] for s in scheds):
        s = a.post(f"{base}/api/v1/admin/schedules", json={"organization_id": t["id"], "source": "workforce", "day_of_month": 3,
                                                           "recipients": [OWNER], "formats": ["pdf"]}, timeout=30).json()
        run = a.post(f"{base}/api/v1/admin/schedules/{s['id']}/run", timeout=60).json()
        rid = run.get("run", {}).get("id") or run.get("id")
        if rid:
            a.post(f"{base}/api/v1/admin/organizations/{t['id']}/reports/{rid}/approve", json={"reviewer": "SQUBECK reviewer"}, timeout=30)
    return {"workspace": WS, "email": OWNER, "password": PASSWORD, "org_id": t["id"]}


if __name__ == "__main__":
    print(json.dumps(setup(sys.argv[1], sys.argv[2], Path(sys.argv[3]).read_text().strip())))
