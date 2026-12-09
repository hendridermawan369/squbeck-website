import io

from openpyxl import load_workbook

from backend.api import demos
from backend.modules.reportpilot import compute


def test_periods_and_snapshot_matches_raw_data():
    periods = compute.available_periods()
    assert len(periods) == 12 and periods[0] == demos.as_of().strftime("%Y-%m")
    p = periods[1]
    snap = compute.work_to_cash(p)
    start, end = compute.month_bounds(p)
    inv = [r for r in demos._work_orders() if r["invoice_date"] and start.isoformat() <= r["invoice_date"] <= end.isoformat()]
    k = {x["key"]: x for x in snap["kpis"]}
    assert k["invoices"]["value"] == len(inv) and abs(k["invoiced"]["value"] - sum(r["invoice_amount"] for r in inv)) < 0.01
    assert snap["trend"][-1]["invoiced"] == k["invoiced"]["value"] and len(snap["trend"]) == 6
    assert compute.narrative(snap).startswith("Invoiced was USD")


def test_generate_approve_download_and_freeze(client):
    p = compute.available_periods()[1]
    r = client.post("/api/v1/reportpilot/reports", json={"source": "work_to_cash", "period": p})
    assert r.status_code == 201, r.text
    rep = r.json()
    assert rep["status"] == "Draft" and rep["version"] == 1
    pdf = client.get(f"/api/v1/reportpilot/reports/{rep['id']}/download?format=pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and "DRAFT" in pdf.headers["content-disposition"]
    assert client.post(f"/api/v1/reportpilot/reports/{rep['id']}/approve", json={"reviewer": "X"}).status_code == 422
    ok = client.post(f"/api/v1/reportpilot/reports/{rep['id']}/approve", json={"reviewer": "Finance Manager"}).json()
    assert ok["status"] == "Approved" and ok["reviewer"] == "Finance Manager"
    assert client.post(f"/api/v1/reportpilot/reports/{rep['id']}/approve", json={"reviewer": "Someone Else"}).status_code == 409
    x = client.get(f"/api/v1/reportpilot/reports/{rep['id']}/download?format=xlsx")
    wb = load_workbook(io.BytesIO(x.content))
    assert wb.sheetnames == ["Summary", "Report", "Trend", "Breakdown", "Detail", "Definitions"]
    assert wb["Report"]["B6"].value == "Approved" and wb["Summary"]["A2"].value == "Invoiced"
    assert wb["Summary"]["C2"].value == rep["kpis"][0]["value"]  # downloads render the frozen snapshot
    again = client.post("/api/v1/reportpilot/reports", json={"source": "work_to_cash", "period": p}).json()
    assert again["version"] == 2 and again["status"] == "Draft"


def test_workforce_report_and_validation(client):
    p = compute.available_periods()[0]
    rep = client.post("/api/v1/reportpilot/reports", json={"source": "workforce", "period": p}).json()
    k = {x["key"]: x["value"] for x in rep["kpis"]}
    assert k["headcount"] == demos.headcount_snapshot(demos._employees(), demos.as_of())["headcount"]
    assert client.post("/api/v1/reportpilot/reports", json={"source": "workforce", "period": "2019-01"}).status_code == 422
    assert client.post("/api/v1/reportpilot/reports", json={"source": "nope", "period": p}).status_code == 422
    client.cookies.clear()
    assert client.get(f"/api/v1/reportpilot/reports/{rep['id']}/download?format=pdf").status_code == 404


def test_invoice_export_only_ready_to_bill(client):
    ready = client.get("/api/v1/demos/work-to-cash/work-orders", params={"stage": "Ready to bill", "size": 5}).json()["items"][:3]
    ids = [r["work_order_id"] for r in ready]
    r = client.post("/api/v1/demos/work-to-cash/invoice-export", json={"work_order_ids": ids})
    assert r.status_code == 200
    lines = r.text.strip().splitlines()
    assert lines[0].startswith("draft_invoice_no") and all(any(i.split("-")[-1] in l for l in lines) for i in ids)
    total = sum(float(l.split(",")[-1]) for l in lines[1:])
    assert abs(total - sum(x["invoice_amount"] for x in ready)) < 0.05
    paid = client.get("/api/v1/demos/work-to-cash/work-orders", params={"stage": "Paid", "size": 5}).json()["items"][0]["work_order_id"]
    bad = client.post("/api/v1/demos/work-to-cash/invoice-export", json={"work_order_ids": [paid]})
    assert bad.status_code == 422 and "Paid" in bad.text
