"""HRIS Loan Upload & Report: a CSV of approved loans is checked row by row against the loan policy (N1-N5) and the
file rules (U1-U4); ready rows come back with their schedule and join the outstanding-balance report. Nothing is stored."""
from backend.api import hrdesk, hris

API = "/api/v1/demos/hr-desk/loans"


def _post(client, text):
    return client.post(f"{API}/upload", json={"csv": text})


def test_example_file_shows_ready_and_rejected_rows(client):
    t = client.get(f"{API}/upload-template").json()
    assert t["columns"] == hrdesk.UPLOAD_COLUMNS and t["csv"].startswith(",".join(hrdesk.UPLOAD_COLUMNS))
    r = _post(client, t["csv"]).json()
    assert r["stored"] is False and len(r["rows"]) == 8 and r["ready"] == 5 and r["rejected"] == 3
    bad = {x["approval_ref"] + ":" + x["employee_id"]: " ".join(x["problems"]) for x in r["rows"] if x["status"] == "rejected"}
    assert any("N2" in v for v in bad.values())                       # above the transport limit
    assert any("N4" in v and "settle it first" in v for v in bad.values())  # already repays a transport loan
    assert any("U1" in v and "U2" in v for v in bad.values())         # repeated reference and unknown employee
    ready = [x for x in r["rows"] if x["status"] == "ready"]
    assert all(x["installment"] > 0 and x["first_period"] <= x["last_period"] for x in ready)
    assert r["principal"] == round(sum(x["principal"] for x in ready), 2)
    assert r["report"]["total"]["uploaded"] == 5 and abs(r["report"]["total"]["uploaded_principal"] - r["principal"]) < 0.01


def test_report_matches_active_loans(client):
    rep = client.get(f"{API}/report").json()
    act = [x for x in hris.table("hr_loans") if x["status"] == "Active"]
    assert rep["currency"] == "USD" and [x["loan_type"] for x in rep["rows"]] == hrdesk.LOAN_TYPES
    assert rep["total"]["loans"] == len(act)
    assert abs(rep["total"]["outstanding"] - sum(x["outstanding"] for x in act)) < 0.05
    assert rep["total"]["uploaded"] == 0


def test_file_rules_and_policy_on_single_rows(client):
    t = client.get(f"{API}/upload-template").json()
    head, first_row = t["csv"].splitlines()[0], t["csv"].splitlines()[1]
    ok = _post(client, f"{head}\n{first_row}\n").json()
    assert ok["ready"] == 1
    ref, emp, ltype, principal, months, first = first_row.split(",")
    # the same employee and type twice in one file: the second row counts the first as an open loan
    twice = _post(client, f"{head}\n{first_row}\nX-2,{emp},{ltype},{principal},{months},{first}\n").json()
    assert [x["status"] for x in twice["rows"]] == ["ready", "rejected"] and "N4" in twice["rows"][1]["problems"][0]
    # a closed payroll month, a bad month format, a bad type and a fraction of a month
    rows = [f"A-1,{emp},{ltype},{principal},{months},2026-01", f"A-2,{emp},{ltype},{principal},{months},next month",
            f"A-3,{emp},Car loan,500,5,{first}", f"A-4,{emp},{ltype},500,2.5,{first}", f"A-5,{emp},{ltype},-10,5,{first}"]
    r = _post(client, head + "\n" + "\n".join(rows) + "\n").json()
    codes = [" ".join(x["problems"]) for x in r["rows"]]
    assert r["ready"] == 0 and "U4" in codes[0] and "YYYY-MM" in codes[1] and "U3" in codes[2] and "whole number" in codes[3] and "positive" in codes[4]
    # a type written in another case is accepted as that type
    assert _post(client, f"{head}\nB-1,{emp},{ltype.upper()},{principal},{months},{first}\n").json()["rows"][0]["loan_type"] == ltype


def test_whole_file_problems_are_refused(client):
    assert _post(client, "employee_id,principal\nEMP-00001,100\n").status_code == 422          # missing columns
    assert _post(client, ",".join(hrdesk.UPLOAD_COLUMNS) + "\n").status_code == 422            # header only
    many = ",".join(hrdesk.UPLOAD_COLUMNS) + "\n" + "\n".join(f"R{i},EMP-00001,Transport,100,2,2026-10" for i in range(101))
    assert _post(client, many).status_code == 422                                              # over 100 rows
    assert client.post(f"{API}/upload", json={"csv": "x" * 20001}).status_code == 422          # too long
    assert client.post(f"{API}/upload", json={"csv": "a", "store": True}).status_code == 422   # extra fields refused


def test_hris_page_has_the_upload_and_the_module_is_tried(client):
    html = client.get("/portfolio/human-resources-information-system/demo").text
    assert "data-loan-upload" in html and "loanupload.js" in html and "Nothing is sent to payroll." in html
    from backend.content import catalog
    hr = next(s for s in catalog.SUITES if s["slug"] == "hris")
    mod = next(m for m in catalog.suite_modules(hr) if m["name"] == "Loan Upload & Report")
    assert mod["status"] == "Functional Demo" and mod["evidence"].endswith("#loans")


def test_loans_added_from_an_earlier_upload_count_as_open_loans(client):
    t = client.get(f"{API}/upload-template").json()
    head, first_row = t["csv"].splitlines()[0], t["csv"].splitlines()[1]
    first = _post(client, f"{head}\n{first_row}\n").json()["rows"][0]
    assert first["status"] == "ready"
    existing = [{"approval_ref": first["approval_ref"], "employee_id": first["employee_id"], "loan_type": first["loan_type"],
                 "installment": first["installment"]}]
    ref, emp, ltype, principal, months, fd = first_row.split(",")
    # a second file with a new reference for the same employee and loan type is refused (N4)
    again = client.post(f"{API}/upload", json={"csv": f"{head}\nLC-NEW-01,{emp},{ltype},{principal},{months},{fd}\n", "existing": existing}).json()
    assert again["rows"][0]["status"] == "rejected" and "N4" in again["rows"][0]["problems"][0]
    assert "earlier upload" in again["rows"][0]["problems"][0]
    # the same reference cannot be used again either (U1)
    reused = client.post(f"{API}/upload", json={"csv": f"{head}\n{ref},{emp},Employee advance,100,1,{fd}\n", "existing": existing}).json()
    assert any(p.startswith("U1") and "earlier upload in this tab" in p for p in reused["rows"][0]["problems"])
    # and earlier uploads count toward affordability (N3): a large tab total refuses a further loan of another type
    heavy = [{"approval_ref": f"X-{i}", "employee_id": emp, "loan_type": "Housing support", "installment": 5000} for i in range(1)]
    capped = client.post(f"{API}/upload", json={"csv": f"{head}\nLC-NEW-02,{emp},Employee advance,100,1,{fd}\n", "existing": heavy}).json()
    assert capped["rows"][0]["status"] == "rejected" and any(p.startswith("N3") for p in capped["rows"][0]["problems"])
    # without the tab's loans the same row is ready, so the refusals above come from them
    assert _post(client, f"{head}\nLC-NEW-02,{emp},Employee advance,100,1,{fd}\n").json()["rows"][0]["status"] == "ready"
