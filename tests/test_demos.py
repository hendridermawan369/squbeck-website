from datetime import date

from backend.api import demos


def test_work_to_cash_summary_is_internally_consistent(client):
    d = client.get("/api/v1/demos/work-to-cash/summary").json()
    assert sum(d["stages"].values()) == d["work_orders"] == 5000
    assert d["kpis"]["approved_unbilled_count"] == d["stages"]["Ready to bill"]
    assert round(sum(d["unbilled_aging"].values()), 2) == d["kpis"]["approved_unbilled_value"]
    rows = demos._work_orders()
    for r in rows:  # invoice value rule: labour + parts * 1.15
        assert abs(r["invoice_amount"] - round(r["labour_hours"] * r["labour_rate"] + r["parts_cost"] * 1.15, 2)) < 0.02
        if r["stage"] == "Paid" and r["match_status"] == "Matched":
            assert r["payment_amount"] == r["invoice_amount"]


def test_no_invoice_before_acceptance_or_payment_before_invoice():
    for r in demos._work_orders():
        if r["invoice_date"]:
            assert r["acceptance_date"] and r["invoice_date"] > r["acceptance_date"] >= r["completion_date"]
        if r["payment_date"]:
            assert r["payment_date"] >= r["invoice_date"]


def test_filters_and_paging(client):
    all_ = client.get("/api/v1/demos/work-to-cash/work-orders", params={"size": 5}).json()
    assert all_["total"] == 5000 and len(all_["items"]) == 5
    south = client.get("/api/v1/demos/work-to-cash/summary", params={"region": "Surabaya"}).json()
    assert 0 < south["work_orders"] < 5000
    aged = client.get("/api/v1/demos/work-to-cash/work-orders", params={"stage": "Ready to bill", "sort": "age", "direction": "desc"}).json()["items"]
    ages = [i["unbilled_age_days"] for i in aged]
    assert ages == sorted(ages, reverse=True)
    assert client.get("/api/v1/demos/work-to-cash/work-orders", params={"stage": "Nope"}).status_code == 422
    assert client.get("/api/v1/demos/work-to-cash/work-orders", params={"sort": "payer;drop"}).status_code == 422


def test_matching_finds_the_true_invoice_for_most_unreferenced_receipts(client):
    lines = client.get("/api/v1/demos/work-to-cash/unidentified").json()["items"]
    assert lines
    con = demos._con()
    truth = dict(con.execute("SELECT bank_line_id, ar_invoice_id_truth FROM eng_bank_lines WHERE work_order_id IS NULL").fetchall())
    con.close()
    top1 = 0
    for line in lines:
        c = client.get(f"/api/v1/demos/work-to-cash/unidentified/{line['bank_line_id']}/candidates").json()["candidates"]
        assert "ar_invoice_id_truth" not in str(c)
        if c and c[0]["ar_invoice_id"] == truth[line["bank_line_id"]]:
            top1 += 1
    assert top1 / len(lines) >= 0.8, top1 / len(lines)


def test_candidate_rules_unit():
    line = {"amount": 980.0, "statement_date": "2026-09-10", "payer": "X"}
    inv = lambda i, amt, lab, d="2026-08-20": {"customer_name": "X", "invoice_date": d, "invoice_amount": amt, "labour_amount": lab, "work_order_id": f"WO-{i}", "ar_invoice_id": f"AR-{i}"}
    c = demos.match_candidates(line, [inv(1, 980.0, 500), inv(2, 1000.0, 1000), inv(3, 1010.0, 100), inv(4, 980.0, 500, "2026-09-11")])
    assert [x["ar_invoice_id"] for x in c] == ["AR-1", "AR-2", "AR-3"]  # exact > withholding > bank charge; future invoice excluded
    assert c[1]["reason"].startswith("Invoice less 2%")


def test_headcount_on_a_date_uses_history():
    emps = [{"join_date": "2020-01-01", "terminate_date": "2025-06-30", "terminate_category": "Contract end"},
            {"join_date": "2025-03-01", "terminate_date": None, "terminate_category": None},
            {"join_date": "2026-01-15", "terminate_date": None, "terminate_category": None}]
    for e in emps:
        e.update({"group_name": "G", "department": "D", "location": "L", "employment_type": "Permanent", "gender": "F", "age_band": "30-39"})
    assert demos.headcount_snapshot(emps, date(2025, 6, 29))["headcount"] == 2
    assert demos.headcount_snapshot(emps, date(2025, 6, 30))["headcount"] == 1  # separation date is not employed
    s = demos.headcount_snapshot(emps, date(2026, 3, 31))
    assert s["headcount"] == 2 and s["hires_12m"] == 1 and s["exits_12m"] == 1


def test_workforce_endpoints(client):
    now = client.get("/api/v1/demos/workforce/summary").json()
    past = client.get("/api/v1/demos/workforce/summary", params={"as_of": "2024-12-31"}).json()
    assert now["headcount"] != past["headcount"] and len(now["movement"]) == 24
    assert client.get("/api/v1/demos/workforce/summary", params={"as_of": "2030-01-01"}).status_code == 422
    assert client.get("/api/v1/demos/workforce/summary", params={"as_of": "bad"}).status_code == 422
    emp = client.get("/api/v1/demos/workforce/employees", params={"q": "EMP-0001", "status": "all"}).json()
    assert emp["total"] >= 1 and "date_of_birth" not in emp["items"][0] and "id_number" not in emp["items"][0]
    leave = client.get("/api/v1/demos/workforce/leave").json()
    assert all(i["available_days"] >= 0 for i in leave["items"])
    assert all(abs(i["accrued_days"] + i["carried_forward_days"] - i["used_days"] - i["expired_days"] - i["reserved_pending_days"] - i["available_days"]) < 0.11 for i in leave["items"])
