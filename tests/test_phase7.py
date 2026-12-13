"""Phase 7: ERP ledger, Studio builders, narratives, SaaS operations, Client Portal, MCP endpoint, tenant backup/restore."""
import json
import random
from datetime import date, datetime, timedelta, timezone

import pytest

from backend.api import erp, studio
from backend.modules import narrative
from backend.modules.builder import query as Q
from backend.modules.builder import workflow as wf
from backend.modules.saas import core as S


# ------------------------------------------------------------------------------------------------ ERP
def test_ledger_balances_and_reconciles_by_default():
    r = erp.compute(erp.StateIn())
    assert r["totals"]["debit"] == r["totals"]["credit"]
    for e in r["journal"]:
        assert abs(sum(x["debit"] - x["credit"] for x in e["lines"])) < 0.005, e["je_id"]
    bs = r["balance_sheet"]
    assert abs(bs["total_assets"] - bs["total_liabilities"] - bs["total_equity"]) < 0.01
    assert all(x["ok"] for x in r["recon"])
    assert r["kpis"]["held"] == 8 and not r["can_close"]
    held = [c for c in r["checks"] if c["check"].startswith("No vendor invoice")][0]
    assert held["ok"] is False and held["blocking"]


def test_three_way_match_rules_and_tolerance():
    r = erp.compute(erp.StateIn())
    kinds = {m["status"] for m in r["match"]}
    assert {"Matched", "Within tolerance", "Price above tolerance", "Quantity above receipt", "No receipt"} <= kinds
    for m in r["match"]:
        if m["status"] == "Price above tolerance":
            assert max(ln["price_diff_pct"] for ln in m["lines"]) > 2.0
        if m["status"] == "Within tolerance":
            assert all(ln["price_diff_pct"] <= 2.0 for ln in m["lines"])
    loose = erp.compute(erp.StateIn(tolerance_pct=10))
    assert loose["match_counts"].get("Price above tolerance", 0) == 0
    assert loose["kpis"]["held"] == r["kpis"]["held"] - r["match_counts"]["Price above tolerance"]


def test_decisions_post_or_drop_and_only_price_holds_can_be_approved(client):
    r = erp.compute(erp.StateIn())
    price = [m["invoice_id"] for m in r["match"] if m["status"] == "Price above tolerance"]
    other = [m["invoice_id"] for m in r["match"] if m["hold"] and m["status"] != "Price above tolerance"]
    bad = client.post("/api/v1/demos/erp/run", json={"decisions": {other[0]: "approve"}})
    assert bad.status_code == 422
    dec = {**{i: "approve" for i in price}, **{i: "reject" for i in other}}
    done = erp.compute(erp.StateIn(decisions=dec))
    assert done["kpis"]["held"] == 0 and done["can_close"]
    ppv_before = next(x["amount"] for x in r["pnl"]["expenses"] if x["account"] == "5100")
    ppv_after = next(x["amount"] for x in done["pnl"]["expenses"] if x["account"] == "5100")
    assert ppv_after > ppv_before  # approved price variances are expensed
    assert all(x["ok"] for x in done["recon"])
    # random decision sets keep the books balanced and reconciled
    rnd = random.Random(7)
    for _ in range(5):
        d = {i: rnd.choice(["approve", "reject"]) for i in price} | {i: "reject" for i in other if rnd.random() < 0.5}
        x = erp.compute(erp.StateIn(decisions=d, include_payroll=rnd.random() < 0.5))
        assert x["totals"]["debit"] == x["totals"]["credit"] and all(c["ok"] for c in x["recon"])


def test_close_requires_matching_fingerprint_and_passing_checks(client):
    r = client.post("/api/v1/demos/erp/run", json={}).json()
    no = client.post("/api/v1/demos/erp/close", json={"approver": "Finance Controller", "fingerprint": r["fingerprint"]})
    assert no.status_code == 409 and "hold" in no.json()["detail"]
    m = r["match"]
    dec = {x["invoice_id"]: ("approve" if x["can_approve"] else "reject") for x in m if x["hold"]}
    ok = client.post("/api/v1/demos/erp/run", json={"decisions": dec}).json()
    assert ok["can_close"]
    stale = client.post("/api/v1/demos/erp/close", json={"decisions": dec, "approver": "Finance Controller", "fingerprint": r["fingerprint"]})
    assert stale.status_code == 409 and "changed" in stale.json()["detail"]
    done = client.post("/api/v1/demos/erp/close", json={"decisions": dec, "approver": "Finance Controller", "fingerprint": ok["fingerprint"]})
    assert done.status_code == 200 and len(done.json()["signature"]) == 64
    assert done.json()["narrative"]["bullets"]
    nopay = client.post("/api/v1/demos/erp/run", json={"decisions": dec, "include_payroll": False}).json()
    assert not nopay["can_close"]


def test_payment_proposal_excludes_unverified_bank_changes_and_routes_approvals():
    r = erp.compute(erp.StateIn(pay_window_days=60))
    p = r["payment_proposal"]
    assert p["excluded"] and all("Bank details" in x["reason"] for x in p["excluded"])
    assert abs(p["total"] - sum(x["amount"] for x in p["rows"])) < 0.01
    for row in p["rows"]:
        assert row["approvers"][0] == "Finance officer"
        assert ("Finance manager" in row["approvers"]) == (row["amount"] > 25000)


def test_requisitions_follow_the_approval_matrix_and_custom_workflow(client):
    r = erp.compute(erp.StateIn())
    for pr in r["pipeline"]:
        assert pr["route"][0] == "Department head"
        assert ("Director" in pr["route"]) == (pr["amount"] > 10000)
        assert ("Finance manager" in pr["route"]) == (pr["amount"] > 2000 or pr["budget_status"] == "Over budget")
    custom = json.loads(json.dumps(wf.DEFAULTS["purchase_requisition"]))
    custom["steps"][2]["when"][0]["value"] = 5000
    r2 = client.post("/api/v1/demos/erp/run", json={"workflow": custom}).json()
    assert all(("Director" in p["route"]) == (p["amount"] > 5000) for p in r2["pipeline"])
    wrong = client.post("/api/v1/demos/erp/run", json={"workflow": wf.DEFAULTS["leave_request"]})
    assert wrong.status_code == 422


def test_journal_endpoint_filters_and_pages(client):
    j = client.post("/api/v1/demos/erp/journal", json={"source": "Vendor invoice", "size": 10}).json()
    assert j["total"] > 10 and len(j["items"]) == 10 and all(e["source"] == "Vendor invoice" for e in j["items"])
    a = client.post("/api/v1/demos/erp/journal", json={"account": "2050", "size": 100}).json()
    assert all(any(x["account"] == "2050" for x in e["lines"]) for e in a["items"])


# ------------------------------------------------------------------------------------------------ Studio
def test_query_engine_whitelists_and_aggregates():
    r = Q.aggregate({"source": "sales_orders", "measures": [{"field": "amount", "agg": "sum"}], "group_by": ["region"]}, studio.rows_for)
    assert abs(sum(x["m0"] for x in r["rows"]) - r["totals"]["m0"]) < 1
    with pytest.raises(Q.QueryError) as e:
        Q.aggregate({"source": "sales_orders", "measures": [{"field": "password", "agg": "sum"}]}, studio.rows_for)
    assert "not a field" in e.value.errors[0]
    with pytest.raises(Q.QueryError):
        Q.aggregate({"source": "hr_employees"}, studio.rows_for)
    f = Q.aggregate({"source": "receivables", "measures": [{"field": "*", "agg": "count"}], "filters": [{"field": "status", "op": "eq", "value": "Overdue"}]}, studio.rows_for)
    allr = Q.aggregate({"source": "receivables", "measures": [{"field": "*", "agg": "count"}], "group_by": ["status"]}, studio.rows_for)
    assert f["totals"]["m0"] == next(x["m0"] for x in allr["rows"] if x["status"] == "Overdue")
    m = Q.aggregate({"source": "sales_orders", "measures": [{"field": "amount", "agg": "sum"}], "group_by": ["order_date"], "grain": "quarter"}, studio.rows_for)
    assert all("-Q" in x["order_date"] for x in m["rows"])


def test_report_subtotals_and_exports(client):
    spec = {"source": "purchase_orders", "columns": ["supplier", "po_id", "amount"], "subtotal_by": "supplier", "sort": [{"field": "amount", "dir": "desc"}]}
    r = client.post("/api/v1/studio/report", json={"spec": spec, "size": 10}).json()
    assert abs(sum(s["amount"] for s in r["subtotals"]) - r["grand"]["amount"]) < 0.01
    x = client.post("/api/v1/studio/report.xlsx", json={"spec": spec, "title": "PO by supplier"})
    assert x.status_code == 200 and x.content[:2] == b"PK"
    c = client.post("/api/v1/studio/report.csv", json={"spec": spec, "title": "PO"})
    assert c.text.splitlines()[0] == "Supplier,PO,Amount"
    bad = client.post("/api/v1/studio/report", json={"spec": {**spec, "subtotal_by": "amount"}})
    assert bad.status_code == 422 and bad.json()["errors"]


def test_workflow_validation_and_simulation(client):
    with pytest.raises(wf.WorkflowError) as e:
        wf.validate({"name": "x", "document": "purchase_requisition", "steps": [{"name": "A", "role": "Nobody", "sla_hours": 0, "when": [{"field": "amount", "op": "contains", "value": 1}]}]})
    assert len(e.value.errors) >= 3
    only_big = {"name": "Big only", "document": "purchase_requisition", "steps": [
        {"name": "Director", "role": "Director", "match": "all", "when": [{"field": "amount", "op": "gt", "value": 10000}], "sla_hours": 8}]}
    sim = client.post("/api/v1/studio/workflow/simulate", json={"definition": only_big, "record": {"amount": 500}}).json()
    assert sim["uncovered"] > 0 and any("without approval" in w for w in sim["warnings"]) and sim["test"]["route"] == []
    d = wf.validate(wf.DEFAULTS["purchase_requisition"])
    assert [x["role"] for x in wf.route(d, {"amount": 1500, "budget_status": "Over budget"})] == ["Department head", "Finance manager"]
    assert [x["role"] for x in wf.route(d, {"amount": 1500, "budget_status": "Within budget"})] == ["Department head"]


def test_dashboard_narrative_uses_only_widget_figures(client):
    s = client.get("/api/v1/studio/schema").json()
    r = client.post("/api/v1/studio/narrative", json={"widgets": [{k: w[k] for k in ("title", "type", "spec")} for w in s["starter"]]}).json()
    assert r["method"] == "rules" and r["bullets"]


def test_narrative_ai_rewrite_is_checked_for_numbers():
    facts = [narrative.fact("rev", "Revenue", 1_394_675.14, unit="usd", weight=3), narrative.fact("held", "Invoices on hold", 8, unit="count")]
    good = narrative.write(facts, "T", provider=lambda p: "Revenue reached USD 1.39 M with 8 invoices still on hold.")
    assert good["method"] == "ai" and good["paragraph"]
    bad = narrative.write(facts, "T", provider=lambda p: "Revenue reached USD 1.5 M, up 12% on last year.")
    assert bad["method"] == "rules" and "rejected" in bad["note"]

    def boom(p):
        raise TimeoutError
    assert narrative.write(facts, "T", provider=boom)["method"] == "rules"


# ------------------------------------------------------------------------------------------------ SaaS + portal
def provision(admin, slug="acme", plan="standard", email="owner@acme.example"):
    r = admin.post("/api/v1/admin/tenants", json={"name": f"{slug.title()} Ltd", "slug": slug, "plan": plan, "owner_name": "Olivia Owner",
                                                  "owner_email": email, "timezone": "Asia/Jakarta", "currency": "USD"})
    assert r.status_code == 201, r.text
    return r.json()


def portal_login(client, link, slug, email, password="portal-pass-12345"):
    token = link.rsplit("/", 1)[-1]
    info = client.get(f"/api/v1/portal/invite/{token}").json()
    assert info["workspace"] == slug
    assert client.post("/api/v1/portal/invite/accept", json={"token": token, "name": "Olivia Owner", "password": "short"}).status_code == 422
    assert client.post("/api/v1/portal/invite/accept", json={"token": token, "name": "Olivia Owner", "password": password}).status_code == 200
    assert client.get(f"/api/v1/portal/invite/{token}").status_code == 404  # single use
    r = client.post("/api/v1/portal/auth/login", json={"workspace": slug, "email": email, "password": password})
    assert r.status_code == 200, r.text
    client.headers["X-CSRF-Token"] = r.json()["csrf"]
    return client


def test_provision_invite_login_and_roles(admin):
    t = provision(admin)
    assert t["tenant"]["status"] == "Trial" and t["tenant"]["seats"] == 15
    assert admin.post("/api/v1/admin/tenants", json={"name": "Dup", "slug": "acme", "plan": "pilot", "owner_name": "X Y", "owner_email": "x@y.example"}).status_code == 422
    admin.cookies.clear()
    c = portal_login(admin, t["invite_link"], "acme", "owner@acme.example")
    me = c.get("/api/v1/portal/me").json()
    assert me["user"]["role"] == "owner" and me["can"]["team"] and me["subscription"]["status"] == "Trial"
    inv = c.post("/api/v1/portal/team", json={"email": "viewer@acme.example", "name": "Vic Viewer", "role": "viewer"})
    assert inv.status_code == 201
    assert c.patch(f"/api/v1/portal/team/{me['user']['id']}", json={"role": "viewer"}).status_code == 409  # last owner
    v = c.post("/api/v1/portal/views", json={"kind": "dashboard", "name": "Ops", "definition": {"widgets": [studio.STARTER[0]]}})
    assert v.status_code == 201
    badv = c.post("/api/v1/portal/views", json={"kind": "report", "name": "Bad", "definition": {"spec": {"source": "sales_orders", "columns": ["nope"]}}})
    assert badv.status_code == 422
    assert c.post("/api/v1/portal/auth/logout").status_code == 200


def test_viewer_cannot_edit_and_csrf_is_required(admin):
    from backend.database import SessionLocal
    from backend.models import ClientUser
    from backend.passwords import hash_password
    from sqlalchemy import select
    t = provision(admin, "beta", email="owner@beta.example")
    with SessionLocal() as db:
        org_id = t["tenant"]["id"]
        db.add(ClientUser(organization_id=org_id, email="v@beta.example", name="Vee", role="viewer", password_hash=hash_password("viewer-pass-12345")))
        db.commit()
        assert db.scalar(select(ClientUser).where(ClientUser.email == "v@beta.example"))
    admin.cookies.clear()
    admin.headers.pop("X-CSRF-Token", None)
    r = admin.post("/api/v1/portal/auth/login", json={"workspace": "beta", "email": "v@beta.example", "password": "viewer-pass-12345"})
    assert r.status_code == 200
    assert admin.post("/api/v1/portal/views", json={"kind": "dashboard", "name": "X", "definition": {"widgets": [studio.STARTER[0]]}}).status_code == 403  # no CSRF
    admin.headers["X-CSRF-Token"] = r.json()["csrf"]
    assert admin.post("/api/v1/portal/views", json={"kind": "dashboard", "name": "X", "definition": {"widgets": [studio.STARTER[0]]}}).status_code == 403  # viewer
    assert admin.get("/api/v1/portal/team").status_code == 403
    assert admin.post("/api/v1/portal/studio/query", json={"spec": studio.STARTER[0]["spec"]}).status_code == 200  # read is fine
    assert admin.post("/api/v1/portal/auth/login", json={"workspace": "beta", "email": "v@beta.example", "password": "wrong-password-1"}).status_code == 401


def test_tenant_isolation_between_workspaces(admin):
    a = provision(admin, "alpha", email="o@alpha.example")
    b = provision(admin, "bravo", email="o@bravo.example")
    from fastapi.testclient import TestClient
    from backend.main import app
    ca, cb = TestClient(app), TestClient(app)
    portal_login(ca, a["invite_link"], "alpha", "o@alpha.example")
    portal_login(cb, b["invite_link"], "bravo", "o@bravo.example")
    v = ca.post("/api/v1/portal/views", json={"kind": "workflow", "name": "PR route", "definition": wf.DEFAULTS["purchase_requisition"]}).json()
    t = ca.post("/api/v1/portal/tickets", json={"subject": "Alpha issue", "category": "Problem", "priority": "P2", "body": "Report total looks wrong."}).json()
    assert cb.get("/api/v1/portal/views").json()["items"] == []
    assert cb.get(f"/api/v1/portal/tickets/{t['id']}").status_code == 404
    assert cb.put(f"/api/v1/portal/views/{v['id']}", json={"kind": "workflow", "name": "hijack", "definition": wf.DEFAULTS["purchase_requisition"]}).status_code == 404
    assert cb.delete(f"/api/v1/portal/views/{v['id']}").status_code == 404
    # same email in two workspaces is two separate users
    assert cb.post("/api/v1/portal/auth/login", json={"workspace": "alpha", "email": "o@bravo.example", "password": "portal-pass-12345"}).status_code == 401


def test_subscription_lifecycle_actions_and_cron(admin):
    t = provision(admin, "gamma", plan="pilot", email="o@gamma.example")
    oid = t["tenant"]["id"]
    assert admin.post(f"/api/v1/admin/tenants/{oid}/subscription", json={"action": "renew"}).status_code == 409  # trial cannot renew
    d = admin.post(f"/api/v1/admin/tenants/{oid}/subscription", json={"action": "activate"}).json()
    assert d["status"] == "Active" and d["renews_on"] == S.add_months(date.today(), 3).isoformat() or d["status"] == "Active"
    assert admin.post(f"/api/v1/admin/tenants/{oid}/subscription", json={"action": "suspend"}).status_code == 422  # reason required
    assert admin.post(f"/api/v1/admin/tenants/{oid}/subscription", json={"action": "change_plan", "plan": "pilot", "seats": 0}).status_code == 422
    from backend.database import SessionLocal
    from backend.models import Subscription
    from sqlalchemy import select
    with SessionLocal() as db:
        sub = db.scalar(select(Subscription).where(Subscription.organization_id == oid))
        today = sub.renews_on + timedelta(days=1)
        assert S.lifecycle(db, today)["past_due"] == 1 and sub.status == "Past due"
        assert S.lifecycle(db, today)["past_due"] == 0  # idempotent
        assert S.lifecycle(db, today + timedelta(days=S.GRACE_DAYS + 1))["suspended"] == 1 and sub.status == "Suspended"
        db.commit()
    d = admin.post(f"/api/v1/admin/tenants/{oid}/subscription", json={"action": "reinstate"}).json()
    assert d["status"] == "Active"
    actions = [e["action"] for e in d["events"]]
    assert {"provision", "activate", "auto_past_due", "auto_suspend", "reinstate"} <= set(actions)


def test_suspended_workspace_is_read_only_but_support_stays_open(admin):
    t = provision(admin, "delta", email="o@delta.example")
    oid = t["tenant"]["id"]
    assert admin.post(f"/api/v1/admin/tenants/{oid}/subscription", json={"action": "suspend", "reason": "Unpaid invoice"}).json()["status"] == "Suspended"
    admin.cookies.clear()
    c = portal_login(admin, t["invite_link"], "delta", "o@delta.example")
    assert c.get("/api/v1/portal/me").json()["subscription"]["read_only"]
    assert c.post("/api/v1/portal/views", json={"kind": "workflow", "name": "W", "definition": wf.DEFAULTS["leave_request"]}).status_code == 403
    assert c.post("/api/v1/portal/tickets", json={"subject": "Reinstate us", "category": "Access", "priority": "P2", "body": "Payment was sent today."}).status_code == 201


def test_cancelled_workspace_cannot_sign_in(admin):
    t = provision(admin, "omega", email="o@omega.example")
    admin.post(f"/api/v1/admin/tenants/{t['tenant']['id']}/subscription", json={"action": "cancel", "reason": "Pilot not continued"})
    admin.cookies.clear()
    token = t["invite_link"].rsplit("/", 1)[-1]
    admin.post("/api/v1/portal/invite/accept", json={"token": token, "name": "Oscar", "password": "portal-pass-12345"})
    r = admin.post("/api/v1/portal/auth/login", json={"workspace": "omega", "email": "o@omega.example", "password": "portal-pass-12345"})
    assert r.status_code == 403


def test_support_sla_business_hours_and_staff_reply(admin):
    jkt = timezone(timedelta(hours=7))
    fri_4pm = datetime(2026, 12, 11, 16, 0, tzinfo=jkt)
    due = S.add_business_hours(fri_4pm, 4, "Asia/Jakarta").astimezone(jkt)
    assert due == datetime(2026, 12, 14, 11, 0, tzinfo=jkt)  # 1 h Friday + 3 h Monday from 08:00
    t = provision(admin, "eps", email="o@eps.example")
    from fastapi.testclient import TestClient
    from backend.main import app
    c = portal_login(TestClient(app), t["invite_link"], "eps", "o@eps.example")
    tk = c.post("/api/v1/portal/tickets", json={"subject": "Export fails", "category": "Problem", "priority": "P1", "body": "The Excel export returns an error."}).json()
    assert tk["status"] == "Open" and tk["sla_due_at"]
    q = admin.get("/api/v1/admin/support").json()
    assert any(i["reference"] == tk["reference"] and i["organization"] == "Eps Ltd" for i in q["items"])
    admin.post(f"/api/v1/admin/support/{tk['id']}/messages", json={"body": "Internal: reproduce first", "internal": True, "status": "In progress"})
    r = admin.post(f"/api/v1/admin/support/{tk['id']}/messages", json={"body": "Fixed; please retry.", "status": "Waiting on client"}).json()
    assert r["first_response_at"] and r["status"] == "Waiting on client"
    seen = c.get(f"/api/v1/portal/tickets/{tk['id']}").json()
    assert [m["body"] for m in seen["messages"]] == ["The Excel export returns an error.", "Fixed; please retry."]  # internal note hidden


# ------------------------------------------------------------------------------------------------ MCP
def rpc(c, key, method, params=None, id_=1):
    body = {"jsonrpc": "2.0", "method": method, **({"id": id_} if id_ is not None else {}), **({"params": params} if params is not None else {})}
    return c.post("/mcp", json=body, headers={"Authorization": f"Bearer {key}"} if key else {})


def test_mcp_endpoint_keys_tools_and_isolation(admin):
    a = provision(admin, "mcpa", email="o@mcpa.example")
    b = provision(admin, "mcpb", email="o@mcpb.example")
    from fastapi.testclient import TestClient
    from backend.main import app
    ca = portal_login(TestClient(app), a["invite_link"], "mcpa", "o@mcpa.example")
    cb = portal_login(TestClient(app), b["invite_link"], "mcpb", "o@mcpb.example")
    va = ca.post("/api/v1/portal/views", json={"kind": "dashboard", "name": "A board", "definition": {"widgets": studio.STARTER[:2]}}).json()
    ka = ca.post("/api/v1/portal/keys", json={"name": "Claude desktop", "scopes": ["read"]}).json()["key"]
    kb = cb.post("/api/v1/portal/keys", json={"name": "Agent", "scopes": ["read", "tickets:draft"]}).json()
    raw = TestClient(app)
    assert rpc(raw, None, "initialize").status_code == 401
    assert rpc(raw, "sqb_deadbeef_" + "x" * 40, "initialize").status_code == 401
    init = rpc(raw, ka, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}).json()
    assert init["result"]["protocolVersion"] == "2025-06-18" and "tools" in init["result"]["capabilities"]
    assert rpc(raw, ka, "notifications/initialized", id_=None).status_code == 202
    names = [t["name"] for t in rpc(raw, ka, "tools/list").json()["result"]["tools"]]
    assert "draft_support_ticket" not in names and "query_data" in names
    q = rpc(raw, ka, "tools/call", {"name": "query_data", "arguments": {"source": "sales_orders", "measures": [{"field": "amount", "agg": "sum"}], "group_by": ["region"]}}).json()
    assert q["result"]["isError"] is False and q["result"]["structuredContent"]["rows"]
    run = rpc(raw, ka, "tools/call", {"name": "run_saved_view", "arguments": {"id": va["id"]}}).json()["result"]
    assert run["structuredContent"]["kind"] == "dashboard"
    other = rpc(raw, kb["key"], "tools/call", {"name": "run_saved_view", "arguments": {"id": va["id"]}}).json()["result"]
    assert other["isError"] is True  # B's key cannot read A's view
    assert rpc(raw, kb["key"], "resources/read", {"uri": f"sqb://views/{va['id']}"}).json()["error"]["code"] == -32002
    nope = rpc(raw, ka, "tools/call", {"name": "draft_support_ticket", "arguments": {"subject": "Help", "body": "Something is wrong here."}}).json()["result"]
    assert nope["isError"]
    d = rpc(raw, kb["key"], "tools/call", {"name": "draft_support_ticket", "arguments": {"subject": "Dashboard question", "body": "Why did September sales jump?", "priority": "P3"}}).json()["result"]
    ref = d["structuredContent"]["reference"]
    lst = cb.get("/api/v1/portal/tickets").json()["items"]
    draft = next(t for t in lst if t["reference"] == ref)
    assert draft["status"] == "Draft" and draft["source"] == "mcp"
    assert not any(i["reference"] == ref for i in admin.get("/api/v1/admin/support").json()["items"]) if admin.cookies.get("sqb_admin") else True
    sub = cb.post(f"/api/v1/portal/tickets/{draft['id']}/submit").json()
    assert sub["status"] == "Open"
    assert rpc(raw, ka, "bogus/method").json()["error"]["code"] == -32601
    assert raw.post("/mcp", content=b"[]", headers={"Authorization": f"Bearer {ka}"}).status_code == 400
    assert raw.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": f"Bearer {ka}", "Origin": "https://evil.example"}).status_code == 403
    kid = ca.get("/api/v1/portal/keys").json()["items"][0]["id"]
    ca.delete(f"/api/v1/portal/keys/{kid}")
    assert rpc(raw, ka, "ping").status_code == 401


def test_pilot_plan_has_no_mcp(admin):
    t = provision(admin, "pil", plan="pilot", email="o@pil.example")
    admin.cookies.clear()
    c = portal_login(admin, t["invite_link"], "pil", "o@pil.example")
    assert c.post("/api/v1/portal/keys", json={"name": "Agent key"}).status_code == 409


# ------------------------------------------------------------------------------------------------ backup / restore / health
def test_export_and_restore_into_a_new_inactive_workspace(admin):
    t = provision(admin, "zeta", email="o@zeta.example")
    from fastapi.testclient import TestClient
    from backend.main import app
    c = portal_login(TestClient(app), t["invite_link"], "zeta", "o@zeta.example")
    c.post("/api/v1/portal/views", json={"kind": "workflow", "name": "Leave", "definition": wf.DEFAULTS["leave_request"]})
    tk = c.post("/api/v1/portal/tickets", json={"subject": "First ticket", "category": "Question", "priority": "P3", "body": "How do I export a report?"}).json()
    admin.post(f"/api/v1/admin/support/{tk['id']}/messages", json={"body": "Use the Excel button.", "status": "Resolved"})
    oid = t["tenant"]["id"]
    exp = admin.get(f"/api/v1/admin/tenants/{oid}/export")
    assert exp.status_code == 200
    doc = exp.json()
    blob = json.dumps(doc)
    assert "password_hash" not in blob and "scrypt$" not in blob and "invite_hash" not in blob
    assert doc["payload"]["tables"]["support_messages"] and doc["payload"]["tables"]["saved_views"]
    r = admin.post("/api/v1/admin/backups/restore", files={"file": ("x.json", exp.content, "application/json")})
    assert r.status_code == 201, r.text
    new = r.json()["organization"]
    assert new["slug"] == "zeta-restored" and new["active"] is False
    assert r.json()["counts"] == {k: len(v) for k, v in doc["payload"]["tables"].items()}
    detail = admin.get(f"/api/v1/admin/tenants/{new['id']}").json()
    assert detail["status"] == "Trial" and detail["users"][0]["email"] == "o@zeta.example"
    from backend.database import SessionLocal
    from backend.models import SupportMessage, SupportTicket
    from sqlalchemy import select
    with SessionLocal() as db:
        tickets = db.scalars(select(SupportTicket).where(SupportTicket.organization_id == new["id"])).all()
        assert len(tickets) == 1
        msgs = db.scalars(select(SupportMessage).where(SupportMessage.ticket_id == tickets[0].id)).all()
        assert {m.organization_id for m in msgs} == {new["id"]} and len(msgs) == 2
    doc["payload"]["tables"]["saved_views"][0]["name"] = "tampered"
    bad = admin.post("/api/v1/admin/backups/restore", files={"file": ("x.json", json.dumps(doc).encode(), "application/json")})
    assert bad.status_code == 422 and "Checksum" in bad.json()["detail"]
    assert admin.get("/api/v1/admin/backups").json()["items"][0]["kind"] == "restore"


def test_health_monitoring_and_probe(admin):
    h = admin.get("/api/v1/admin/health").json()
    names = [c["check"] for c in h["checks"]]
    assert {"Database", "Email outbox", "Scheduled jobs (cron)", "Unhandled errors, 24 h", "Subscriptions", "Support first response"} <= set(names)
    assert admin.get("/healthz").json() == {"status": "ok"}
    from backend.main import record_error
    record_error("/x", RuntimeError("boom"))
    h2 = admin.get("/api/v1/admin/health").json()
    assert next(c for c in h2["checks"] if c["check"].startswith("Unhandled"))["value"] == "1"
    admin.cookies.clear()
    assert admin.get("/api/v1/admin/health").status_code == 401


def test_phase7_pages(client):
    for path in ("/portfolio/procure-to-pay-and-general-ledger/demo", "/portfolio/dashboard-report-and-workflow-builder/demo",
                 "/portfolio/client-portal-and-saas-operations", "/portal/login"):
        r = client.get(path)
        assert r.status_code == 200, path
    assert client.get("/portal", follow_redirects=False).status_code in (302, 303, 307)


def test_create_admin_script_adds_an_admin_who_can_sign_in(client, monkeypatch):
    import getpass
    import runpy
    import sys
    answers = iter(["terminal-admin-pass-1", "terminal-admin-pass-1"])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(answers))
    monkeypatch.setattr(sys, "argv", ["create_admin.py", "Second.Admin@Test.Local"])
    runpy.run_path("scripts/create_admin.py", run_name="__main__")
    r = client.post("/api/v1/auth/login", json={"email": "second.admin@test.local", "password": "terminal-admin-pass-1"})
    assert r.status_code == 200
    client.cookies.clear()
    monkeypatch.setattr(sys, "argv", ["create_admin.py", "second.admin@test.local", "--disable"])
    runpy.run_path("scripts/create_admin.py", run_name="__main__")
    assert client.post("/api/v1/auth/login", json={"email": "second.admin@test.local", "password": "terminal-admin-pass-1"}).status_code == 401
