from pathlib import Path

from backend.modules.databridge import engine as E

SAMPLES = Path(__file__).resolve().parents[1] / "frontend" / "static" / "samples"


def upload(client, name, target):
    with open(SAMPLES / name, "rb") as fh:
        return client.post(f"/api/v1/databridge/imports?target={target}", files={"file": (name, fh.read())})


def test_csv_header_detection_mapping_validation_commit_rollback(client):
    r = upload(client, "work-orders-export.csv", "work_orders")
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["header_row"] == 2 and job["columns"][0] == "WO No"
    m = job["mapping"]
    assert m["work_order_id"] == "WO No" and m["customer_name"] == "Client" and m["amount_usd"] == "Invoice amount"
    assert m["labour_hours"] == "Man hours" and m["completion_date"] == "Date completed" and m["job_type"] == "Service type"
    v = client.post(f"/api/v1/databridge/imports/{job['id']}/validate", json={"mapping": m}).json()
    assert v["total_rows"] == 60 and v["invalid_rows"] == 6 and v["valid_rows"] == 54 and v["quality_score"] == 90.0
    msgs = " ".join(e["message"] for x in v["errors"] for e in x["errors"])
    for expected in ["not a date", "not a number", "duplicate of row", "expected one of", "required", "formula"]:
        assert expected in msgs, expected
    c = client.post(f"/api/v1/databridge/imports/{job['id']}/commit").json()
    assert c["status"] == "Committed" and c["summary"]["committed_rows"] == 54
    assert len(client.get("/api/v1/databridge/records?target=work_orders").json()["items"]) == 54
    # Re-importing the same file now flags every key as already imported
    j2 = upload(client, "work-orders-export.csv", "work_orders").json()
    v2 = client.post(f"/api/v1/databridge/imports/{j2['id']}/validate", json={"mapping": m}).json()
    assert v2["valid_rows"] == 0 and "already imported" in str(v2["errors"])
    rb = client.post(f"/api/v1/databridge/imports/{job['id']}/rollback").json()
    assert rb["status"] == "Rolled back" and rb["summary"]["rolled_back_rows"] == 54
    assert client.get("/api/v1/databridge/records?target=work_orders").json()["items"] == []
    assert client.post(f"/api/v1/databridge/imports/{job['id']}/rollback").status_code == 409


def test_xlsx_indonesian_headers_and_aliases(client):
    job = upload(client, "employees-hr-export.xlsx", "employees").json()
    m = job["mapping"]
    assert m["employee_id"] == "NIK" and m["full_name"] == "Nama Lengkap" and m["join_date"] == "Tanggal Masuk"
    v = client.post(f"/api/v1/databridge/imports/{job['id']}/validate", json={"mapping": m}).json()
    assert v["total_rows"] == 80 and v["invalid_rows"] == 3
    assert any(p["employment_type"] == "Permanent" for p in v["preview"])  # "Tetap" -> Permanent
    assert "before join date" in str(v["errors"])


def test_sessions_are_isolated_and_required_fields_enforced(client):
    job = upload(client, "work-orders-export.csv", "work_orders").json()
    bad = client.post(f"/api/v1/databridge/imports/{job['id']}/validate", json={"mapping": {"work_order_id": "WO No"}})
    assert bad.status_code == 422 and "required fields" in bad.text
    client.cookies.clear()
    assert client.post(f"/api/v1/databridge/imports/{job['id']}/validate", json={"mapping": job["mapping"]}).status_code == 404
    assert client.get("/api/v1/databridge/imports").json()["imports"] == []


def test_rejects_wrong_types_and_oversize(client):
    assert client.post("/api/v1/databridge/imports?target=work_orders", files={"file": ("x.exe", b"MZ")}).status_code == 422
    assert client.post("/api/v1/databridge/imports?target=work_orders", files={"file": ("x.xlsx", b"not a zip")}).status_code == 422
    big = b"a,b\n" + b"1,2\n" * 600_000
    assert client.post("/api/v1/databridge/imports?target=work_orders", files={"file": ("big.csv", big)}).status_code == 422
    assert client.post("/api/v1/databridge/imports?target=nope", files={"file": ("a.csv", b"a,b\n1,2")}).status_code == 422


def test_converters():
    assert E.to_date("45658") .isoformat() == "2025-01-01" and E.to_date("05/03/2026").isoformat() == "2026-03-05"
    assert str(E.to_decimal("Rp 1.234.567,89")) == "1234567.89" and str(E.to_decimal("$1,234.50")) == "1234.50"
    assert str(E.to_decimal("7,5")) == "7.5"


def test_bank_statement_import_feeds_receipt_matching(client):
    before = client.get("/api/v1/demos/work-to-cash/unidentified").json()
    job = upload(client, "bank-statement-export.csv", "bank_lines").json()
    m = job["mapping"]
    assert job["header_row"] == 3 and m["amount"] == "Kredit" and m["payer"] == "Nama Pengirim" and m["statement_date"] == "Tanggal"
    v = client.post(f"/api/v1/databridge/imports/{job['id']}/validate", json={"mapping": m}).json()
    assert v["valid_rows"] == 9 and v["invalid_rows"] == 3
    client.post(f"/api/v1/databridge/imports/{job['id']}/commit")
    after = client.get("/api/v1/demos/work-to-cash/unidentified").json()
    assert after["imported"] == 9 and after["total"] == before["total"] + 9
    reasons = set()
    for line in [x for x in after["items"] if x.get("source") == "Imported"]:
        c = client.get(f"/api/v1/demos/work-to-cash/unidentified/{line['bank_line_id']}/candidates").json()
        if c["candidates"]:
            reasons.add(c["candidates"][0]["reason"].split(" (")[0].split(" by ")[0])
    assert {"Exact amount", "Invoice less 2% withholding on labour", "Short"} <= reasons
    # another browser session does not see these lines
    client.cookies.clear()
    assert client.get("/api/v1/demos/work-to-cash/unidentified").json()["imported"] == 0
