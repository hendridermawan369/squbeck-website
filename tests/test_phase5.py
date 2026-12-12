"""Phase 5 demos: TimeOps rules engine, school fee allocation, clinic & pharmacy stock rules, FinSight forecast, manpower plan."""
from datetime import date, datetime

import pytest

from backend.modules.timeops import engine as E

T = "/api/v1/demos/timeops"


# ------------------------------------------------------------------ TimeOps engine (unit)
STAFF = [{"employee_id": "E1", "full_name": "A", "department": "Ops", "location": "Plant", "device_id": "FP1", "device_pin": "1", "roster_group": "Rotating shifts"},
         {"employee_id": "E2", "full_name": "B", "department": "Fin", "location": "HQ", "device_id": "FACE", "device_pin": "2", "roster_group": "Office hours"}]


def punches(*items):
    return [{"device_id": d, "device_user": u, "punched_at": t, "raw_status": 0, "device_type": "face" if d == "FACE" else "fingerprint"} for d, u, t in items]


def card(result, emp, day):
    return next(c for c in result["cards"] if c["employee_id"] == emp and c["work_date"] == day)


def test_night_shift_crossing_midnight_is_one_shift_with_overtime_needing_approval():
    roster = [{"employee_id": "E1", "work_date": "2026-09-14", "shift_code": "N"}]
    raw = punches(("FP1", "1", "2026-09-14T22:50:00"), ("FP1", "1", "2026-09-15T09:05:00"))
    r = E.compute(STAFF, roster, raw, [], E.Rules())
    c = card(r, "E1", "2026-09-14")
    assert c["status"] == "Complete" and c["ot_hours"] == 0 and c["ot_unapproved_hours"] == 2.0
    r2 = E.compute(STAFF, roster, raw, [{"employee_id": "E1", "work_date": "2026-09-14", "hours_approved": 1.5, "status": "Approved"}], E.Rules())
    c2 = card(r2, "E1", "2026-09-14")
    assert c2["ot_hours"] == 1.5 and c2["ot_unapproved_hours"] == 0.5
    r3 = E.compute(STAFF, roster, raw, [], E.Rules(require_ot_approval=False, ot_rounding=30))
    assert card(r3, "E1", "2026-09-14")["ot_hours"] == 2.0


def test_duplicates_wrong_keys_unmapped_users_and_grace():
    roster = [{"employee_id": "E2", "work_date": "2026-09-15", "shift_code": "O"}]
    raw = punches(("FACE", "E2", "2026-09-15T08:07:00"), ("FACE", "E2", "2026-09-15T08:07:40"), ("FACE", "E2", "2026-09-15T17:02:00"), ("FP1", "999", "2026-09-15T07:00:00"))
    r = E.compute(STAFF, roster, raw, [], E.Rules(grace_minutes=5))
    c = card(r, "E2", "2026-09-15")
    assert r["duplicates_removed"] == 1 and r["unmapped_punches"] == 1
    assert c["late_minutes"] == 7 and c["worked_hours"] == round((8 * 60 + 55 - 60) / 60, 2)
    assert card(E.compute(STAFF, roster, raw, [], E.Rules(grace_minutes=10)), "E2", "2026-09-15")["late_minutes"] == 0
    assert any(e["type"] == "Unmapped device user" for e in r["exceptions"])


def test_missing_punch_correction_and_absence_marked_as_leave():
    roster = [{"employee_id": "E1", "work_date": "2026-09-16", "shift_code": "M"}, {"employee_id": "E1", "work_date": "2026-09-17", "shift_code": "M"}]
    raw = punches(("FP1", "1", "2026-09-16T06:55:00"))
    r = E.compute(STAFF, roster, raw, [], E.Rules())
    assert card(r, "E1", "2026-09-16")["status"] == "Missing punch" and card(r, "E1", "2026-09-17")["status"] == "Absent"
    fixed = E.compute(STAFF, roster, raw, [], E.Rules(), [E.Correction("E1", "2026-09-16", "set_out", "15:05"), E.Correction("E1", "2026-09-17", "mark_leave")])
    assert card(fixed, "E1", "2026-09-16")["status"] == "Complete" and card(fixed, "E1", "2026-09-17")["status"] == "Leave"
    assert not [e for e in fixed["exceptions"] if e["employee_id"] == "E1"]


def test_rest_day_work_is_rest_day_overtime():
    roster = [{"employee_id": "E1", "work_date": "2026-09-20", "shift_code": "OFF"}]
    raw = punches(("FP1", "1", "2026-09-20T07:00:00"), ("FP1", "1", "2026-09-20T12:10:00"))
    r = E.compute(STAFF, roster, raw, [{"employee_id": "E1", "work_date": "2026-09-20", "hours_approved": 5, "status": "Approved"}], E.Rules())
    c = card(r, "E1", "2026-09-20")
    assert c["status"] == "Rest-day work" and c["rest_day_hours"] == 5.0


# ------------------------------------------------------------------ TimeOps API
def test_timeops_api_rules_change_results(client):
    base = client.post(f"{T}/run", json={}).json()
    loose = client.post(f"{T}/run", json={"rules": {"require_ot_approval": False}}).json()
    paid = lambda d: sum(e["ot_hours"] + e["rest_day_hours"] for e in d["employees"])
    assert paid(loose) > paid(base) and len(loose["exceptions"]) < len(base["exceptions"])
    assert client.post(f"{T}/run", json={"rules": {"ot_rounding": 7}}).status_code == 422
    assert client.post(f"{T}/run", json={"corrections": [{"employee_id": "x", "work_date": "2026-09-14", "kind": "set_in", "value": "7am"}]}).status_code == 422
    e = next(x for x in base["exceptions"] if x["type"] == "Missing punch" and not x["clock_out"])
    fixed = client.post(f"{T}/run", json={"corrections": [{"employee_id": e["employee_id"], "work_date": e["work_date"], "kind": "set_out", "value": "15:00" if e["shift"] != "Night" else "07:00"}]}).json()
    assert len(fixed["exceptions"]) == len(base["exceptions"]) - 1
    csv = client.post(f"{T}/export.csv", json={})
    assert csv.status_code == 200 and csv.text.count("\n") == 181 and int(csv.headers["x-open-exceptions"]) == len(base["exceptions"])
    assert client.get(f"{T}/raw?size=5").json()["tiles"][2]["value"] == "12"


# ------------------------------------------------------------------ school fees
S = "/api/v1/demos/school"


def test_school_allocation_is_oldest_first_and_conserves_money(client):
    from backend.api import school
    a = school.allocate()
    students, invoices, payments = school.store()
    paid_in = sum(p["amount"] for p in payments if p["student_id"])
    applied = sum(i["paid"] for i in a["invoices"]) + sum(s["credit"] for s in a["students"].values())
    assert abs(paid_in - applied) < 0.05
    for sid in list(students)[:200]:
        invs = sorted([i for i in a["invoices"] if i["student_id"] == sid], key=lambda i: (i["due_date"], i["issued_date"], i["invoice_id"]))
        seen_open = False
        for i in invs:  # once an invoice is not fully paid, no later invoice may have money on it
            if seen_open:
                assert i["paid"] == 0
            if i["balance"] > 0:
                seen_open = True


def test_unidentified_assignment_moves_money(client):
    u = client.post(f"{S}/unidentified", json={}).json()
    p = next(x for x in u["items"] if x["candidates"])
    sid = p["candidates"][0]["student_id"]
    before = client.post(f"{S}/overview", json={}).json()
    after_u = client.post(f"{S}/unidentified", json={"assignments": {p["payment_id"]: sid}}).json()
    assert after_u["total"] == u["total"] - 1
    after = client.post(f"{S}/overview", json={"assignments": {p["payment_id"]: sid}}).json()
    assert after["tiles"][2]["value"] == str(u["total"] - 1)
    from backend.api import school
    b, a = school.allocate()["students"][sid], school.allocate({p["payment_id"]: sid})["students"][sid]
    assert round(a["paid"] + a["credit"] - b["paid"] - b["credit"], 2) == round(p["amount"], 2) and before["tiles"]


def test_arrears_stages_and_reminder_drafts(client):
    a = client.post(f"{S}/arrears", json={"min_days": 45}).json()
    assert a["items"] and all(r["days_overdue"] >= 45 and r["stage"] == "Meeting with the finance office" for r in a["items"])
    sid = a["items"][0]["student_id"]
    en = client.get(f"{S}/reminder/{sid}?lang=en").json()["text"]
    idn = client.get(f"{S}/reminder/{sid}?lang=id").json()["text"]
    assert "Dear" in en and "Yth." in idn and a["items"][0]["va_number"] in en
    ok = client.post(f"{S}/arrears", json={}).json()
    paid_up = next(s for s in client.get(f"{S}/students?status=Up to date&size=5").json()["items"])
    assert client.get(f"{S}/reminder/{paid_up['student_id']}").status_code == 409 and ok["total"] >= a["total"]


# ------------------------------------------------------------------ clinic & pharmacy
C = "/api/v1/demos/clinic"


def test_fefo_skips_expired_quarantine_and_short_dated(client):
    from backend.api import clinic
    lots = clinic.t("ph_lots")
    sku = next(lot["sku"] for lot in lots if lot["status"] == "Quarantine" or lot["expiry_date"] < "2026-10-30")
    d = client.post(f"{C}/pharmacy/fefo", json={"sku": sku, "quantity": 100000, "min_shelf_days": 30}).json()
    assert d["short"] > 0 and d["skipped"]
    expiries = [p["expiry_date"] for p in d["picks"]]
    assert expiries == sorted(expiries) and all(p["days_left"] >= 30 and p["status"] == "Released" for p in d["picks"])
    assert client.post(f"{C}/pharmacy/fefo", json={"sku": "NOPE", "quantity": 1}).status_code == 404


def test_reorder_proposal_rounds_to_pack_and_respects_position(client):
    from backend.api import clinic
    d = client.post(f"{C}/pharmacy/reorder", json={"safety_days": 7, "cover_days": 30}).json()
    packs = {p["sku"]: p["pack_size"] for p in clinic.t("ph_products")}
    for r in d["items"]:
        if r["suggested"]:
            assert r["status"] == "Order now" and r["suggested"] % max(1, packs[r["sku"]]) == 0
            assert r["usable"] + r["on_order"] < r["reorder_point"]
    more = client.post(f"{C}/pharmacy/reorder", json={"safety_days": 30, "cover_days": 60}).json()
    assert more["order_value"] >= d["order_value"]


@pytest.mark.parametrize("view", ["appointments", "billing", "stock"])
def test_clinic_views_hold_no_clinical_or_identity_fields(client, view):
    d = client.get(f"{C}/{view}?size=20").json()
    keys = {c["key"] for c in d["columns"]}
    assert not keys & {"diagnosis", "note", "patient_name", "full_name", "date_of_birth", "phone"}
    assert d["total"] > 0


# ------------------------------------------------------------------ FinSight
F = "/api/v1/demos/finsight"


def test_forecast_reconciles_and_reacts_to_scenarios(client):
    base = client.post(f"{F}/forecast", json={}).json()
    for w in base["weeks"]:
        assert w["closing"] == pytest.approx(w["opening"] + w["in_ar"] + w["in_run"] - w["out_ap"] - w["out_payroll"] - w["out_tax"] - w["out_run"], abs=3)
    assert len(base["weeks"]) == 13 and base["weeks"][1]["opening"] == base["weeks"][0]["closing"]
    late = client.post(f"{F}/forecast", json={"collection_delay_days": 30}).json()
    assert late["closing"] < base["closing"]
    defer = client.post(f"{F}/forecast", json={"defer_payables_days": 30}).json()
    assert defer["lowest"]["closing"] >= base["lowest"]["closing"]
    strict = client.post(f"{F}/forecast", json={"collection_delay_days": 30, "min_cash": 3_000_000}).json()
    assert strict["breaches"]
    assert client.post(f"{F}/forecast", json={"collection_delay_days": 400}).status_code == 422


@pytest.mark.parametrize("view", ["receivables", "payables", "budget", "close"])
def test_finsight_views(client, view):
    d = client.get(f"{F}/{view}?size=5").json()
    assert d["tiles"] and d["charts"] and d["total"] >= len(d["items"])


def test_budget_flags_overspend_over_five_percent(client):
    rows = client.get(f"{F}/budget?size=100").json()["items"]
    for r in rows:
        assert (r["status"] == "Over budget") == (r["variance_pct"] > 5)


def test_manpower_plan(client):
    d = client.get("/api/v1/demos/hris/manpower?size=50").json()
    for r in d["items"]:
        assert r["gap"] == r["approved"] - r["actual"] - r["open_vacancies"]
        assert (r["status"] == "Over plan") == (r["actual"] > r["approved"])


@pytest.mark.parametrize("slug", ["attendance-and-overtime-engine", "school-fee-collection", "clinic-and-pharmacy-operations", "finance-cash-and-budget-insight"])
def test_phase5_demo_pages(client, slug):
    r = client.get(f"/portfolio/{slug}/demo")
    assert r.status_code == 200 and "style=" not in r.text and "<script>" not in r.text
    assert client.get(f"/portfolio/{slug}").status_code == 200


def test_today_is_the_data_date():
    from backend.api import demos
    assert demos.as_of() == date(2026, 9, 30) and datetime  # all Phase 5 rules are evaluated on the data date
