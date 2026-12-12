"""Phase 6 demos: PayFlow, ServiceTrack, StockIQ, SalesPulse, DocuFlow."""
from datetime import datetime

import pytest

from backend.modules.payflow import engine as P
from backend.modules.servicetrack import sla as S

PF = "/api/v1/demos/payflow"


# ------------------------------------------------------------------ PayFlow
def master(**kw):
    m = {"employee_id": "E1", "full_name": "A", "department": "Ops", "site": "Plant", "grade": "G3", "base_monthly": 865.0, "transport_allowance": 45.0,
         "meal_per_day": 4.5, "shift_allowance": 30.0, "bank_name": "BCA", "bank_account": "•••• 1234", "join_date_in_period": None,
         "exit_date_in_period": None, "loan_installment": 0.0, "loan_outstanding": 0.0}
    m.update(kw)
    return m


def test_proration_overtime_tax_and_net():
    cards = [{"employee_id": "E1", "ot_hours": 2.0, "rest_day_hours": 0.0, "status": "Complete"},
             {"employee_id": "E1", "ot_hours": 0.0, "rest_day_hours": 5.0, "status": "Rest-day work"}]
    r = P.compute([master(join_date_in_period="2026-09-16")], {}, cards, P.Policy())
    ln = r["lines"][0]
    assert ln["days_factor"] == pytest.approx(15 / 30, abs=1e-4) and ln["base"] == round(865 * 0.5, 2)
    hourly = 865 / 173
    assert ln["overtime"] == round(hourly * (1 * 1.5 + 1 * 2.0) + hourly * 5 * 2.0, 2)
    assert ln["meal"] == 9.0
    assert ln["net"] == round(ln["gross"] - ln["social"] - ln["tax"] - ln["loan"], 2)
    assert P.tax_for(450, P.Policy()) == 0 and P.tax_for(1150, P.Policy()) == round(600 * 0.05 + 100 * 0.15, 2)
    work = P.compute([master(join_date_in_period="2026-09-16")], {}, [], P.Policy(proration="working"))["lines"][0]
    assert work["days_factor"] == round(11 / 22, 4)


def test_checks_block_and_hold():
    r = P.compute([master(bank_account=None, bank_name=None)], {"E1": 100.0}, [], P.Policy())
    assert r["blocking"] == 1 and any("Net pay up" in c[1] for c in r["lines"][0]["checks"])
    held = P.compute([master(bank_account=None, bank_name=None)], {}, [], P.Policy(), {"E1"})
    assert held["blocking"] == 0 and held["totals"]["bank_total"] == 0 and held["totals"]["held_total"] == held["totals"]["net"]
    assert held["fingerprint"] != r["fingerprint"]


def test_maker_checker_signature_and_release(client):
    base = client.post(f"{PF}/run", json={}).json()
    assert base["blocking"] > 0
    no_bank = [ln["employee_id"] for ln in base["lines"] if not ln["bank_account"]]
    body = {"holds": no_bank}
    r = client.post(f"{PF}/run", json=body).json()
    assert r["blocking"] == 0 and abs(r["totals"]["net"] - r["totals"]["bank_total"] - r["totals"]["held_total"]) < 0.01
    fp = r["fingerprint"]
    assert client.post(f"{PF}/approve", json={**body, "maker": "Rina", "checker": "rina", "fingerprint": fp}).status_code == 409
    assert client.post(f"{PF}/approve", json={"maker": "Rina", "checker": "Budi", "fingerprint": base["fingerprint"]}).status_code == 409  # still blocking
    ok = client.post(f"{PF}/approve", json={**body, "maker": "Rina", "checker": "Budi", "fingerprint": fp})
    assert ok.status_code == 200
    token = ok.json()["token"]
    bank = client.post(f"{PF}/bank-file.csv", json={**body, "token": token})
    assert bank.status_code == 200 and f"{r['totals']['bank_total']:.2f}" in bank.text.splitlines()[-1]
    slips = client.post(f"{PF}/payslips.pdf", json={**body, "token": token})
    assert slips.status_code == 200 and slips.content[:4] == b"%PDF"
    changed = client.post(f"{PF}/bank-file.csv", json={**body, "policy": {"ot_first_hour": 1.6}, "token": token})
    assert changed.status_code == 409
    assert client.post(f"{PF}/bank-file.csv", json={**body, "token": "0" * 64}).status_code == 409


# ------------------------------------------------------------------ ServiceTrack
def test_business_hours_and_pauses():
    cal = S.Calendar()
    fri = datetime(2026, 9, 25, 16, 0)
    assert S.business_hours(fri, datetime(2026, 9, 26, 9, 0), cal) == 2.0          # Fri 16–17 + Sat 08–09
    assert S.business_hours(fri, datetime(2026, 9, 26, 9, 0), S.Calendar(saturday=False)) == 1.0
    assert S.business_hours(datetime(2026, 9, 27, 10, 0), datetime(2026, 9, 27, 12, 0), cal) == 0.0  # Sunday
    ev = [{"event": "created", "at": "2026-09-28T09:00"}, {"event": "responded", "at": "2026-09-28T09:30"},
          {"event": "pause_start", "at": "2026-09-28T10:00"}, {"event": "pause_end", "at": "2026-09-29T10:00"}, {"event": "resolved", "at": "2026-09-29T12:00"}]
    t = {"priority": "P3"}
    r = S.evaluate(t, "Gold", ev, datetime(2026, 9, 30, 15), cal)
    assert r["resolution_h"] == 3.0 and r["sla_state"] == "Met"
    r2 = S.evaluate(t, "Gold", ev, datetime(2026, 9, 30, 15), S.Calendar(pauses_stop_clock=False))
    assert r2["resolution_h"] == 12.0


def test_escalation_levels():
    assert S.state(80, S.Calendar())[0] == "At risk" and S.state(120, S.Calendar())[1].startswith("L2") and S.state(160, S.Calendar())[1].startswith("L3")


def test_servicetrack_api_dispatch_and_calendar(client):
    r = client.post("/api/v1/demos/servicetrack/run", json={}).json()
    un = [t for t in r["open"] if not t["technician_id"]]
    assert un and any(t["sla_state"] == "Breached" for t in r["open"])
    d = client.post(f"/api/v1/demos/servicetrack/dispatch/{un[0]['ticket_id']}", json={}).json()
    assert d["candidates"] and all(un[0]["skill"] in c["skills"] for c in d["candidates"])
    tech = d["candidates"][0]["technician_id"]
    after = client.post("/api/v1/demos/servicetrack/run", json={"assignments": {un[0]["ticket_id"]: tech}}).json()
    assert sum(1 for t in after["open"] if not t["technician_id"]) == len(un) - 1
    assert client.post("/api/v1/demos/servicetrack/run", json={"assignments": {un[0]["ticket_id"]: "TEC-99"}}).status_code == 422
    strict = client.post("/api/v1/demos/servicetrack/run", json={"calendar": {"pauses_stop_clock": False}}).json()
    assert float(strict["tiles"][0]["value"].rstrip("%")) <= float(r["tiles"][0]["value"].rstrip("%"))


# ------------------------------------------------------------------ StockIQ
def test_stock_plan_rules(client):
    p = client.post("/api/v1/demos/stockiq/plan", json={}).json()
    for row in p["rows"]:
        if row["order_qty"]:
            assert row["position"] < row["rop"] and row["order_qty"] == row["max"] - row["position"]
        assert row["max"] >= row["rop"] >= row["safety"] >= 0
    assert sum(v["count"] for v in p["matrix"].values()) == 150
    high = client.post("/api/v1/demos/stockiq/plan", json={"service_level": 99}).json()
    assert sum(r["safety"] for r in high["rows"]) > sum(r["safety"] for r in p["rows"])
    assert client.post("/api/v1/demos/stockiq/plan", json={"service_level": 93}).status_code == 422
    assert client.post("/api/v1/demos/stockiq/plan", json={"abc_a": 85, "abc_b": 85}).status_code == 422


def test_transfers_only_from_excess(client):
    p = client.post("/api/v1/demos/stockiq/plan", json={}).json()
    assert p["transfers"] and all(t["quantity"] > 0 and t["from"] != t["to"] for t in p["transfers"])


@pytest.mark.parametrize("view", ["ageing", "counts"])
def test_stock_views(client, view):
    d = client.get(f"/api/v1/demos/stockiq/{view}?size=5").json()
    assert d["total"] > 0 and d["tiles"]


# ------------------------------------------------------------------ SalesPulse
def test_pipeline_probabilities(client):
    base = client.post("/api/v1/demos/salespulse/pipeline", json={}).json()
    zero = client.post("/api/v1/demos/salespulse/pipeline", json={"probabilities": {k: 0 for k in ["Qualified", "Site survey", "Proposal sent", "Negotiation", "Verbal commit"]}}).json()
    assert sum(x["value"] for x in zero["by_month"]) == 0 and sum(x["value"] for x in base["by_month"]) > 0
    assert client.post("/api/v1/demos/salespulse/pipeline", json={"probabilities": {"Qualified": 10}}).status_code == 422
    assert all(o["days_idle"] >= 21 for o in base["stale"])


@pytest.mark.parametrize("view", ["reps", "products", "customers"])
def test_sales_views(client, view):
    d = client.get(f"/api/v1/demos/salespulse/{view}?size=20").json()
    assert d["total"] > 0 and d["charts"]


def test_customer_status_rules(client):
    rows = client.get("/api/v1/demos/salespulse/customers?size=100").json()["items"]
    for r in rows:
        if r["status"] == "Lost":
            assert r["days_since"] > 150
        if r["status"] == "At risk":
            assert 75 < r["days_since"] <= 150


# ------------------------------------------------------------------ DocuFlow
def test_classifier_accuracy_and_ties():
    from backend.api import demos, docuflow
    truth = {r["intake_id"]: r for r in demos._rows("SELECT * FROM df_inbox")}
    rows = docuflow.intake_rows(docuflow.StateIn())
    confident = [r for r in rows if r["confidence"] >= 0.9]
    correct = sum(1 for r in confident if r["type"] == truth[r["intake_id"]]["true_type"] and r["vendor_id"] == truth[r["intake_id"]]["true_vendor"])
    assert correct == len(confident)  # nothing classified with high confidence is wrong
    assert docuflow.classify("scan0012.pdf")["type"] is None
    assert docuflow.classify("NPWP_Sinar Teknik Mandiri.pdf")["type"] == "NPWP"


def test_verification_completeness_and_approval_rules(client):
    D = "/api/v1/demos/docuflow"
    intake = client.post(f"{D}/intake", json={"extra_files": ["Akta pendirian Prima Elektrik.pdf"]}).json()
    up = next(r for r in intake["items"] if r["intake_id"] == "UP-001")
    assert up["type"] == "DEED" and up["vendor_name"] == "PT Prima Elektrik"
    comp = {r["vendor_id"]: r for r in client.post(f"{D}/completeness", json={}).json()["items"]}
    incomplete = next(v for v in comp.values() if v["status"] == "Incomplete" and list(v["items"].values()).count("Missing") == 1)
    missing = next(k for k, s in incomplete["items"].items() if s == "Missing")
    file = next(r for r in intake["items"] if r["intake_id"].startswith("IN-"))
    dec = {file["intake_id"]: {"action": "accept", "type": missing, "vendor_id": incomplete["vendor_id"]}}
    after = {r["vendor_id"]: r for r in client.post(f"{D}/completeness", json={"decisions": dec}).json()["items"]}
    assert after[incomplete["vendor_id"]]["items"][missing] == "Verified"
    assert client.post(f"{D}/intake", json={"decisions": {file["intake_id"]: {"action": "accept", "type": "XX", "vendor_id": "V-001"}}}).status_code == 422
    packs = client.post(f"{D}/approvals", json={}).json()["items"]
    bad = next(p for p in packs if p["complete_pct"] < 100)
    assert client.post(f"{D}/approvals", json={"approvals": {bad["pack_id"]: "approve"}}).status_code == 409
    ret = client.post(f"{D}/approvals", json={"approvals": {bad["pack_id"]: "return"}}).json()["items"]
    assert next(p for p in ret if p["pack_id"] == bad["pack_id"])["status"] == "Returned to vendor"


@pytest.mark.parametrize("slug", ["payroll-calculation-and-approval", "field-service-sla-tracking", "multi-warehouse-inventory-planning",
                                  "sales-performance-and-pipeline", "vendor-document-intake-and-approval"])
def test_phase6_pages(client, slug):
    r = client.get(f"/portfolio/{slug}/demo")
    assert r.status_code == 200 and "style=" not in r.text and "<script>" not in r.text
    assert client.get(f"/portfolio/{slug}").status_code == 200
