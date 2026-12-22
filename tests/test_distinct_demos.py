"""Business rules behind the reworked flagship demos and the conversation CTAs."""
import pytest

from backend.api import clinic, demos, hrdesk
from backend.content import catalog

HD = "/api/v1/demos/hr-desk"


# --------------------------------------------------------------------------- HR desk
def test_inbox_items_carry_server_checks_and_sla(client):
    d = client.get(f"{HD}/inbox").json()
    assert d["items"] and {x["kind"] for x in d["items"]} == {"leave", "overtime", "claim", "change", "duty", "reimb", "loan"}
    for x in d["items"]:
        assert x["checks"] and x["blocking"] == any(c["result"] == "fail" for c in x["checks"])
        assert x["due"] in ("Overdue", "Due today") or x["due"].startswith("Due in")
    assert sum(d["older_backlog"].values()) > 0  # disclosed, not hidden


def act(client, rid, **body):
    return client.post(f"{HD}/requests/{rid}/action", json={"note": "", **body})


def test_workflow_needs_verify_before_approve_and_a_different_approver(client):
    item = next(x for x in client.get(f"{HD}/inbox").json()["items"] if not x["blocking"])
    r = act(client, item["id"], action="approve", state="Submitted", actor_role="HR manager")
    assert r.status_code == 409 and "submitted" in r.json()["detail"]
    r = act(client, item["id"], action="verify", state="Submitted", actor_role="HR manager")
    assert r.status_code == 409  # verification belongs to the HR administrator
    r = act(client, item["id"], action="verify", state="Submitted", actor_role="HR administrator")
    assert r.status_code == 200 and r.json()["state"] == "Verified"
    r = act(client, item["id"], action="approve", state="Verified", actor_role="HR administrator", verified_by_role="HR administrator")
    assert r.status_code == 409  # only the HR manager approves
    r = act(client, item["id"], action="approve", state="Verified", actor_role="HR manager", verified_by_role="HR administrator")
    assert r.status_code == 200 and r.json()["state"] == "Approved" and r.json()["event"]["actor"] == "HR manager"


def test_failed_check_blocks_verification_unless_override_reason(client):
    item = next(x for x in client.get(f"{HD}/inbox").json()["items"] if x["blocking"])
    # the browser cannot claim the request is clean: the server uses its own checks for inbox items
    r = act(client, item["id"], action="verify", state="Submitted", actor_role="HR administrator", blocking=False)
    assert r.status_code == 409 and "override" in r.json()["detail"]
    r = act(client, item["id"], action="verify", state="Submitted", actor_role="HR administrator", note="Original receipt seen at the desk.")
    assert r.status_code == 200 and "override" in r.json()["event"]["action"]


def test_reject_and_return_need_a_reason(client):
    item = client.get(f"{HD}/inbox").json()["items"][0]
    assert act(client, item["id"], action="return", state="Submitted", actor_role="HR administrator").status_code == 409
    r = act(client, item["id"], action="return", state="Submitted", actor_role="HR administrator", note="Please attach the receipt.")
    assert r.json()["state"] == "Returned to employee"


def test_typed_leave_request_is_checked_against_the_balance(client):
    emps = client.get(f"{HD}/sample-employees").json()["items"]
    empty = next(e for e in emps if e["available_days"] <= 0.5)
    roomy = next(e for e in emps if e["available_days"] >= 10)
    bad = client.post(f"{HD}/requests", json={"employee_id": empty["employee_id"], "kind": "leave", "days": 3}).json()
    good = client.post(f"{HD}/requests", json={"employee_id": roomy["employee_id"], "kind": "leave", "days": 3}).json()
    assert next(c for c in bad["checks"] if c["code"] == "L2")["result"] == "fail" and bad["blocking"]
    assert next(c for c in good["checks"] if c["code"] == "L2")["result"] == "pass"


def test_overtime_daily_limit_and_claim_receipt_rules(client):
    emp = client.get(f"{HD}/sample-employees").json()["items"][3]["employee_id"]
    ot = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "overtime", "hours": 5, "day_type": "Workday"}).json()
    assert next(c for c in ot["checks"] if c["code"] == "O2")["result"] == "fail"
    ok = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "overtime", "hours": 5, "day_type": "Rest day"}).json()
    assert next(c for c in ok["checks"] if c["code"] == "O2")["result"] == "pass"
    cl = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "claim", "category": "Dental", "amount": 40, "document": False}).json()
    assert cl["checks"][0]["code"] == "C1" and cl["checks"][0]["result"] == "fail"


# --------------------------------------------------------------------------- clinic front desk
def test_desk_day_lists_one_branch_and_its_providers(client):
    d = client.get("/api/v1/demos/clinic/desk/day?branch=Depok Clinic").json()
    provs = {p["provider_id"] for p in d["providers"]}
    assert d["date"] == clinic.DESK_DAY.isoformat() and d["appointments"]
    assert all(a["provider_id"] in provs for a in d["appointments"])
    assert client.get("/api/v1/demos/clinic/desk/day?branch=Nowhere").status_code == 404


def test_visit_bill_splits_payer_and_patient_and_lists_documents(client):
    d = client.get("/api/v1/demos/clinic/desk/day").json()
    a = next(x for x in d["appointments"] if x["payer"] == "Sehat Sejahtera Insurance" and x["service"].startswith("GP"))
    bill = client.post("/api/v1/demos/clinic/desk/close-visit", json={"appointment_id": a["appointment_id"], "services": ["GP-01", "MCU-01"]}).json()
    by = {line["code"]: line for line in bill["lines"]}
    assert by["GP-01"]["covered"] and not by["MCU-01"]["covered"]  # the insurer does not cover check-ups
    assert bill["payer_total"] == 18 and bill["patient_total"] == 65 and bill["total"] == 83
    assert "Eligibility confirmed with the insurer" in bill["required_documents"] and bill["claim_needed"]
    r = client.post("/api/v1/demos/clinic/desk/close-visit", json={"appointment_id": a["appointment_id"], "services": ["DEN-04"]})
    assert r.status_code == 422  # a GP does not bill dental work


def test_self_pay_visit_needs_no_claim(client):
    d = client.get("/api/v1/demos/clinic/desk/day").json()
    a = next(x for x in d["appointments"] if x["payer"] == "Self-pay")
    bill = client.post("/api/v1/demos/clinic/desk/close-visit", json={"appointment_id": a["appointment_id"], "services": [a["service"]]}).json()
    assert not bill["claim_needed"] and bill["payer_total"] == 0 and bill["required_documents"] == []


def test_expiry_board_orders_lots_first_expiry_first_out(client):
    d = client.get("/api/v1/demos/clinic/pharmacy/expiry-board?within_days=90").json()
    assert d["groups"]
    for g in d["groups"]:
        dates = [lot["expiry_date"] for lot in g["lots"]]
        assert dates == sorted(dates) and [lot["fefo_rank"] for lot in g["lots"]] == list(range(1, len(dates) + 1))
        for lot in g["lots"]:
            if lot["days_left"] < 0:
                assert lot["action"] == "Remove from shelf"


# --------------------------------------------------------------------------- work order to cash review
def test_review_queue_is_oldest_first_and_suggests_within_tolerance(client):
    d = client.get("/api/v1/demos/work-to-cash/review-queue").json()
    ages = [x["age_days"] for x in d["items"]]
    assert ages == sorted(ages, reverse=True) and d["counts"]["ready"] == d["total"]
    assert d["backlog"]["median_age_days"] > 90  # the deliberate synthetic backlog the page explains
    e = client.get("/api/v1/demos/work-to-cash/review-queue?queue=exceptions").json()
    for x in e["items"]:
        if x["match_status"] == "Short payment":
            assert (x["difference"] <= 50) == (x["suggested"].startswith("Accept bank charge"))


@pytest.mark.parametrize("status,diff,expected", [("Short payment", 12.5, "Accept bank charge"), ("Short payment", 80, "Escalate"),
                                                  ("Partial payment", 400, "Request balance"), ("Withholding evidence missing", 9, "Withholding certificate")])
def test_suggest_decision_rules(status, diff, expected):
    s, why = demos.suggest_decision({"match_status": status, "difference_amount": diff, "withholding_amount": 0})
    assert s.startswith(expected) and why


# --------------------------------------------------------------------------- conversation CTAs
def test_primary_ctas_open_the_short_contact_form(client):
    html = client.get("/").text
    assert 'class="btn btn--primary btn--small nav__cta" href="/contact"' in html
    assert 'href="/solution-builder">Build a detailed brief' in html


def test_contact_carries_project_context(client):
    page = client.get("/contact?project=distributor-ordering-portal").text
    assert "You came from" in page and 'name="project" value="distributor-ordering-portal"' in page
    assert "You came from" not in client.get("/contact?project=not-a-project").text
    demo = client.get("/portfolio/distributor-ordering-portal/demo").text
    assert 'href="/contact?project=distributor-ordering-portal"' in demo


def test_contact_inquiry_stores_valid_project_only(client):
    body = {"kind": "contact", "contact": {"name": "Flow Test", "email": "flow@example.com", "consent": True},
            "topic": None, "project": "human-resources-information-system", "message": "We want an HR desk like the demo for one entity."}
    r = client.post("/api/v1/inquiries/contact", json=body, headers={"Origin": "http://testserver"})
    assert r.status_code in (200, 201), r.text
    assert "Human Resources Information System" in r.json()["brief_markdown"]
    body["project"] = "made-up"
    r = client.post("/api/v1/inquiries/contact", json=body, headers={"Origin": "http://testserver"})
    assert r.status_code in (200, 201) and "Came from: –" in r.json()["brief_markdown"]


def test_pilot_page_explains_scope_and_cost_without_prices(client):
    html = client.get("/how-we-work").text
    assert 'id="pilot"' in html and "What decides the cost" in html
    for x in catalog.PILOT["cost_factors"]:
        assert x.split(",")[0] in html
    assert "Rp" not in html.split('id="pilot"')[1].split("</section>")[0] and "USD" not in html.split('id="pilot"')[1].split("</section>")[0]


def test_preview_without_secret_gets_random_key_but_production_still_refuses(monkeypatch):
    from backend import config
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    a, b = config.load_settings(), config.load_settings()
    assert a.secret_key.startswith("preview-") and len(a.secret_key) > 40 and a.secret_key != b.secret_key
    monkeypatch.setenv("VERCEL_ENV", "production")
    with pytest.raises(RuntimeError):
        config.load_settings()


def test_vercel_build_never_migrates_from_a_preview_by_default(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / "scripts" / "vercel_build.py"
    env = {k: v for k, v in os.environ.items() if k not in ("SECRET_KEY", "MIGRATE_ON_PREVIEW")}
    env.update(VERCEL_ENV="preview", DATABASE_URL="postgresql://prod.invalid/db")
    r = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0 and "migrations skipped" in r.stdout
    env.update(VERCEL_ENV="production")
    r = subprocess.run([sys.executable, str(script)], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode != 0 and "SECRET_KEY" in r.stderr


def test_employee_data_changes_are_checked_before_the_record_changes(client):
    """Employee Request module: data changes from the portal, with self-service, document, duplicate and payroll cut-off checks."""
    items = client.get(f"{HD}/inbox", params={"kind": "change"}).json()["items"]
    assert len(items) == 12 and all(x["kind"] == "change" for x in items)
    by = {x["id"]: {c["code"]: c["result"] for c in x["checks"]} for x in items}
    assert by["DC-2609-007"]["D2"] == "fail"           # job title is not self-service
    assert by["DC-2609-008"]["D3"] == "fail"           # marriage change without its certificate
    assert by["DC-2609-003"]["D4"] == "fail" and by["DC-2609-011"]["D4"] == "warn"   # newer duplicate waits for the older one
    assert by["DC-2609-002"]["D5"] == "warn"           # tax field after the 20th
    clean = next(x for x in items if not x["blocking"])
    v = act(client, clean["id"], action="verify", state="Submitted", actor_role="HR administrator")
    assert v.status_code == 200 and v.json()["state"] == "Verified"
    a = act(client, clean["id"], action="approve", state="Verified", actor_role="HR manager", verified_by_role="HR administrator")
    assert a.json()["state"] == "Approved"
    blocked = act(client, "DC-2609-007", action="verify", state="Submitted", actor_role="HR administrator", blocking=False)
    assert blocked.status_code == 409                    # the server uses its own failed check, not the browser's claim
    emp = client.get(f"{HD}/sample-employees").json()["items"][0]["employee_id"]
    typed = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "change", "field": "Dependants", "document": False}).json()
    assert typed["kind"] == "change" and {c["code"]: c["result"] for c in typed["checks"]}["D3"] == "fail"
    ok = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "change", "field": "Mobile phone"}).json()
    assert not ok["blocking"]


def test_on_duty_trips_are_checked_before_the_travel_order(client):
    """On Duty module: requests before the trip, declarations after it and cancellations, each with its own checks."""
    items = client.get(f"{HD}/inbox", params={"kind": "duty"}).json()["items"]
    assert len(items) == 10 and {x["stage"] for x in items} == {"Request", "Declaration", "Cancellation"}
    by = {x["id"]: {c["code"]: c["result"] for c in x["checks"]} for x in items}
    assert by["OD-2609-003"]["U5"] == "fail"                                   # advance above policy
    assert by["OD-2609-004"]["U4"] == "fail" and by["OD-2609-001"]["U4"] == "warn"   # same engineer booked twice
    assert by["OD-2609-002"]["U2"] == "warn"                                   # short notice
    assert by["OD-2609-008"]["U7"] == "fail"                                   # declaration without receipts
    assert by["OD-2609-007"]["U6"] == "warn"                                   # declared late
    assert by["OD-2609-010"]["U9"] == "warn" and by["OD-2609-009"]["U9"] == "pass"
    blocked = act(client, "OD-2609-003", action="verify", state="Submitted", actor_role="HR administrator", blocking=False)
    assert blocked.status_code == 409
    clean = next(x for x in items if not x["blocking"])
    assert act(client, clean["id"], action="verify", state="Submitted", actor_role="HR administrator").json()["state"] == "Verified"
    emp = client.get(f"{HD}/sample-employees").json()["items"][0]["employee_id"]
    ok = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "duty", "destination": "Medan site", "days": 3}).json()
    assert ok["kind"] == "duty" and ok["advance"] == 255.0 and not ok["blocking"]      # 3 x 45 + 2 nights x 60
    over = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "duty", "destination": "Medan site", "days": 3, "advance": 400}).json()
    assert {c["code"]: c["result"] for c in over["checks"]}["U5"] == "fail"


def test_reimbursements_are_checked_against_the_plan_and_balance(client):
    """Reimbursement Balance & Request: the plan follows the grade, each benefit has a yearly limit."""
    items = client.get(f"{HD}/inbox", params={"kind": "reimb"}).json()["items"]
    assert len(items) == 10
    by = {x["id"]: {c["code"]: c["result"] for c in x["checks"]} for x in items}
    assert by["RB-2609-009"]["R2"] == "fail"                                   # fixed-term: phone & internet only
    assert by["RB-2609-006"]["R3"] == "fail" and by["RB-2609-007"]["R3"] == "fail"   # old receipt, no receipt
    assert by["RB-2609-003"]["R4"] == "warn"                                   # above what is left this year
    assert by["RB-2609-001"]["R5"] == "warn" and by["RB-2609-005"]["R5"] == "warn"   # same phone bill twice
    for x in items:
        assert len(x["balance"]) == 4 and x["benefit"] in {b["type"] for b in x["balance"]}
    blocked = act(client, "RB-2609-009", action="verify", state="Submitted", actor_role="HR administrator", blocking=False)
    assert blocked.status_code == 409
    emp = items[0]["employee_id"]
    bal = client.get(f"{HD}/reimbursement-balance/{emp}").json()
    assert bal["plan"] in ("Staff", "Senior", "Manager") and {b["type"] for b in bal["items"]} == {"Phone & internet", "Fitness", "Professional course", "Work equipment"}
    assert all(round(b["limit"] - b["used"], 2) == b["left"] for b in bal["items"])
    assert client.get(f"{HD}/reimbursement-balance/NOPE").status_code == 404
    ok = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "reimb", "benefit": "Phone & internet", "amount": 1}).json()
    assert ok["kind"] == "reimb" and not ok["blocking"]
    none = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "reimb", "benefit": "Fitness", "amount": 20, "document": False}).json()
    assert {c["code"]: c["result"] for c in none["checks"]}["R3"] == "fail" and none["blocking"]


def test_loans_are_checked_against_policy_pay_and_open_loans(client):
    """Loan Request & Verification: limit per type, affordability against last gross pay, one open loan per type, a schedule for payroll."""
    items = client.get(f"{HD}/inbox", params={"kind": "loan"}).json()["items"]
    assert len(items) == 8
    by = {x["id"]: {c["code"]: c["result"] for c in x["checks"]} for x in items}
    assert all(r == "pass" for r in by["LR-2609-001"].values())
    assert by["LR-2609-004"]["N2"] == "fail"                                   # transport above USD 3,000
    assert by["LR-2609-005"]["N2"] == "fail" and by["LR-2609-005"]["N3"] == "fail"   # advance above one month of pay, unaffordable
    assert by["LR-2609-006"]["N1"] == "fail"                                   # fixed-term asks for housing support
    assert by["LR-2609-007"]["N4"] == "fail"                                   # already repays a transport loan
    for x in items:
        sch = x["schedule"]
        assert round(sch["installment"] * (sch["months"] - 1) + sch["last_installment"], 2) == x["principal"]
        assert sch["first_period"] <= sch["last_period"]
    assert act(client, "LR-2609-006", action="verify", state="Submitted", actor_role="HR administrator", blocking=False).status_code == 409
    emp = next(x["employee_id"] for x in items if x["id"] == "LR-2609-001")
    ok = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "loan", "loan_type": "Employee advance", "principal": 100, "months": 1}).json()
    assert ok["kind"] == "loan" and not ok["blocking"] and ok["schedule"]["months"] == 1
    long = client.post(f"{HD}/requests", json={"employee_id": emp, "kind": "loan", "loan_type": "Employee advance", "principal": 100, "months": 6}).json()
    assert {c["code"]: c["result"] for c in long["checks"]}["N2"] == "fail" and long["blocking"]


def test_typed_requests_are_rechecked_on_the_server_before_verify(client):
    """A request typed in the demo cannot skip a failed check by claiming blocking=false: the server reruns the checks."""
    emp = client.get(f"{HD}/inbox", params={"kind": "loan"}).json()["items"][0]["employee_id"]
    req = {"employee_id": emp, "kind": "loan", "loan_type": "Housing support", "principal": 5800, "months": 48}
    x = client.post(f"{HD}/requests", json=req).json()
    assert x["blocking"] and {c["code"]: c["result"] for c in x["checks"]}["N2"] == "fail"
    rid = x["id"] + "-AB12"                                                     # the browser adds a suffix
    base = dict(action="verify", state="Submitted", actor_role="HR administrator", blocking=False)
    assert act(client, rid, **base).status_code == 409                           # no submitted request sent
    assert act(client, rid, **base, request=req).status_code == 409             # failed check, no override
    assert act(client, rid, **base, request={**req, "principal": 100, "months": 2}).status_code == 409   # does not match the id
    ok = act(client, rid, **{**base, "note": "Approved by the director as an exception"}, request=req)
    assert ok.status_code == 200 and ok.json()["state"] == "Verified"
    big = client.post(f"{HD}/requests", json={**req, "principal": 6000, "months": 36}).json()
    assert {c["code"]: c["result"] for c in big["checks"]}["N2"] == "pass"   # the full housing limit can be submitted


def test_provider_list_covers_each_city_and_links_claims(client):
    """Doctor / Hospital List: placeholder panel providers per city, network status, direct billing and 2026 claims per provider."""
    d = client.get("/api/v1/demos/hris/providers", params={"size": 100}).json()
    rows = d["items"]
    assert d["total"] == len(rows) == 32
    assert {r["city"] for r in rows} == {"Jakarta", "Surabaya", "Medan", "Bandung"}
    assert all(r["name"].startswith("Panel ") for r in rows)                      # placeholders, no real provider names
    assert all(r["network"] == "Out of network" for r in rows if r["status"] == "Suspended")
    assert all(r["direct_billing"] == "No" for r in rows if r["status"] != "Active" or r["type"] not in ("Clinic", "Hospital"))
    from backend.api import hris
    claims_2026 = sum(1 for c in hris.table("hr_claims") if c["claim_date"].startswith("2026") and c["employee_id"] in hris.emp_index())
    assert sum(r["claims_2026"] for r in rows) == claims_2026
    jkt = client.get("/api/v1/demos/hris/providers", params={"q": "jakarta", "size": 100}).json()
    assert jkt["total"] == 8 and all(r["city"] == "Jakarta" for r in jkt["items"])
