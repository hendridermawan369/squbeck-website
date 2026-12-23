"""HRIS datasets, events, distributor ordering rules and the leave audit report."""
import pytest

from backend.api import showcase

DATASETS = ["attendance", "overtime", "leave-requests", "payroll", "claims", "loans", "performance", "training", "career", "recruitment", "organization", "providers"]


@pytest.mark.parametrize("name", DATASETS)
def test_hris_dataset_shape(client, name):
    d = client.get(f"/api/v1/demos/hris/{name}?size=10").json()
    assert d["tiles"] and d["columns"] and d["charts"]
    assert len(d["items"]) <= 10 and d["total"] >= len(d["items"])
    keys = {c["key"] for c in d["columns"]}
    for row in d["items"]:
        assert keys <= set(row), name
    # sensitive fields from the source workbook never reach the browser
    flat = str(d).lower()
    for banned in ("nik", "birth", "bank_account", "npwp", "religion"):
        assert f"'{banned}" not in flat


def test_hris_filters_and_unknown(client):
    all_ = client.get("/api/v1/demos/hris/payroll").json()
    dept = client.get("/api/v1/demos/workforce/filters").json()["departments"][0]
    one = client.get("/api/v1/demos/hris/payroll", params={"department": dept}).json()
    assert 0 < one["total"] < all_["total"]
    assert client.get("/api/v1/demos/hris/salaries").status_code == 404


def test_employee_profile(client):
    emp = client.get("/api/v1/demos/hris/payroll?size=5").json()["items"][0]["employee_id"]
    d = client.get(f"/api/v1/demos/hris/employee/{emp}").json()
    assert d["profile"]["employee_id"] == emp
    assert len(d["leave_history"]) >= 1 and "payroll" in d
    assert client.get("/api/v1/demos/hris/employee/NOPE-1").status_code == 404


def test_events(client):
    up = client.get("/api/v1/demos/events").json()
    assert up["items"] and all(e["seats_left"] >= 0 for e in up["items"])
    assert all(e["starts_at"] >= up["as_of"] for e in up["items"])
    past = client.get("/api/v1/demos/events?when=past").json()["items"]
    assert past and all(e["checked_in"] <= e["registered"] <= e["capacity"] for e in past)
    assert client.get("/api/v1/demos/events?when=tomorrow").status_code == 422


def _pick(client, **kw):
    items = client.get("/api/v1/demos/ordering/catalog?size=60&sort=stock").json()["items"]
    return items[0]


def test_ordering_rules(client):
    dist = client.get("/api/v1/demos/ordering/distributors").json()["items"][0]
    p = _pick(client)
    ok = client.post("/api/v1/demos/ordering/quote", json={"distributor": dist["code"], "lines": [{"sku": p["sku"], "quantity": p["min_order"]}]}).json()
    assert ok["lines"][0]["amount"] == p["case_price"] and ok["currency"] == "IDR"
    bad = client.post("/api/v1/demos/ordering/quote", json={"distributor": dist["code"], "lines": [{"sku": p["sku"], "quantity": p["min_order"] + 1}]}).json()
    assert not bad["can_submit"] and any("multiples" in x for x in bad["problems"])
    short = client.post("/api/v1/demos/ordering/quote", json={"distributor": dist["code"], "lines": [{"sku": p["sku"], "quantity": (p["available_units"] // p["min_order"] + 1) * p["min_order"]}]}).json()
    assert any("available" in x for x in short["problems"])
    assert client.post("/api/v1/demos/ordering/quote", json={"distributor": "X", "lines": [{"sku": p["sku"], "quantity": 1}]}).status_code == 404
    assert client.post("/api/v1/demos/ordering/quote", json={"distributor": dist["code"], "lines": [], "extra": 1}).status_code == 422


def test_volume_discount_and_credit_limit():
    from backend.api import ordering_data as OD
    from backend.api.showcase import Line
    p = max(OD.products().values(), key=lambda x: x["case_price"] * x["available_cases"])
    qty = p["available_cases"] * p["case_size"]
    d = {"credit_limit": 10 ** 12, "lead_days": 3}
    q = showcase.price_order(d, [Line(sku=p["sku"], quantity=qty)], 0)
    rate = 0.03 if q["subtotal"] >= 60_000_000 else 0.015 if q["subtotal"] >= 25_000_000 else 0
    assert q["discount_rate"] == rate and q["discount"] == round(q["subtotal"] * rate)
    tight = showcase.price_order({"credit_limit": 100_000, "lead_days": 3}, [Line(sku=p["sku"], quantity=p["case_size"])], 99_000)
    assert any("credit limit" in x for x in tight["problems"])


def test_leave_audit_report(client):
    from backend.modules.reportpilot import compute
    period = compute.available_periods()[0]
    snap = compute.build("leave_audit", period)
    assert snap["format"] == "audit"
    codes = {row[-1] for row in snap["detail"]["rows"]}
    assert codes and codes <= {"E1", "E2", "E3", "E4"}
    r = client.post("/api/v1/reportpilot/reports", json={"source": "leave_audit", "period": period})
    assert r.status_code in (200, 201), r.text
    rid = r.json()["id"]
    pdf = client.get(f"/api/v1/reportpilot/reports/{rid}/download?format=pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    xlsx = client.get(f"/api/v1/reportpilot/reports/{rid}/download?format=xlsx")
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"


@pytest.mark.parametrize("slug", ["human-resources-information-system", "distributor-ordering-portal", "training-and-events-hub"])
def test_new_demo_pages(client, slug):
    r = client.get(f"/portfolio/{slug}/demo")
    assert r.status_code == 200 and "style=" not in r.text and "<script>" not in r.text
