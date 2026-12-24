"""Building AC Monitoring prototype: example readings for one floor, alerts with their reading and rule,
suspicions never stated as findings, an insufficient-data state, editable tariff and inspection records."""
import re

from backend.api import acmon

API = "/api/v1/demos/ac"
PAGE = "/solutions/suites/building-ac-monitoring/prototype"


def test_floor_has_units_readings_energy_and_cost(client):
    f = client.get(f"{API}/floor").json()
    assert f["tariff"] == acmon.DEFAULT_TARIFF and f["currency"] == "IDR" and len(f["units"]) == 12
    assert "not connected" in f["disclosure"]
    for u in f["units"]:
        assert u["state_now"] in ("Running", "Off", "No reading")
        assert u["cost"] == round(u["kwh"] * f["tariff"])
        assert 0 < u["kwh"] < 40, u                      # a cassette unit on one office day
    assert abs(f["totals"]["kwh"] - sum(u["kwh"] for u in f["units"])) < 0.2


def test_tariff_is_editable_and_validated(client):
    a = client.get(f"{API}/floor?tariff=1000").json()
    b = client.get(f"{API}/floor?tariff=2000").json()
    assert abs(b["totals"]["cost"] - 2 * a["totals"]["cost"]) <= 2
    assert client.get(f"{API}/floor?tariff=50").status_code == 422
    assert client.get(f"{API}/floor?tariff=abc").status_code == 422


def test_every_alert_shows_its_reading_rule_and_only_possible_causes(client):
    units = {u["unit"]: u for u in client.get(f"{API}/floor").json()["units"]}
    found = {(k, a["rule_id"]) for k, u in units.items() for a in u["alerts"]}
    assert found == {("AC-703", "R1"), ("AC-708", "R2"), ("AC-708", "R4"), ("AC-711", "R3")}
    for u in units.values():
        for a in u["alerts"]:
            assert a["confirmed"] is False
            assert re.search(r"\d", a["reading"]), a       # the reading carries the number that triggered it
            assert a["rule"] == acmon.RULE[a["rule_id"]]["rule"]
            assert len(a["possible_causes"]) >= 2 and a["check"]
            assert not re.search(r"\b(failed|faulty|broken|is the cause)\b", " ".join([a["reading"], *a["possible_causes"]]), re.I)


def test_sparse_or_missing_readings_are_not_judged(client):
    units = {u["unit"]: u for u in client.get(f"{API}/floor").json()["units"]}
    gap = units["AC-705"]
    assert any(x["rule_id"] == "R5" for x in gap["insufficient"]) and not gap["alerts"] and gap["kwh_is_partial"]
    assert gap["coverage_pct"] < 90
    nosensor = units["AC-712"]
    assert any(x["rule_id"] == "R4" and "sensor" in x["reading"] for x in nosensor["insufficient"])
    assert gap["data_gap"] == "Missing readings" and nosensor["data_gap"] == "Check not run"
    r = client.get(f"{API}/units/AC-705/readings").json()["items"]
    assert sum(x["kw"] is None for x in r) == 4 * 60 // acmon.STEP_MIN
    assert client.get(f"{API}/units/AC-999/readings").status_code == 404


def test_inspection_record_is_checked_and_not_stored(client):
    ok = client.post(f"{API}/inspections", json={"unit": "AC-708", "rule_id": "R4", "technician": "Dewi", "checked": "Filter and coil inspected",
                                               "found": "Filter heavily clogged, cleaned", "outcome": "Fixed"}).json()
    assert ok["rule_name"] and "not a diagnosis" in ok["note"]
    bad = client.post(f"{API}/inspections", json={"unit": "AC-708", "rule_id": "R4", "technician": "D", "checked": "x", "found": "", "outcome": "Fixed"})
    assert bad.status_code == 422
    assert client.post(f"{API}/inspections", json={"unit": "AC-708", "rule_id": "R9", "technician": "Dewi", "checked": "Filter",
                                                 "found": "Clean", "outcome": "Fixed"}).status_code == 422
    assert client.post(f"{API}/inspections", json={"unit": "AC-708", "rule_id": "R4", "technician": "Dewi", "checked": "Filter checked",
                                                 "found": "Clean", "outcome": "Fixed", "extra": 1}).status_code == 422


def test_page_discloses_once_and_claims_no_hardware(client):
    html = client.get(PAGE).text
    main = html.split('id="main"', 1)[1].split("</main>", 1)[0]
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", main))
    assert text.count("Example readings, not a live building") == 1
    assert "not connected to any building, controller, meter, gateway or PLC" in text
    assert not re.search(r"\b(live fault detection|real-time|connected to your|detects faults)\b", text, re.I)
    assert 'href="/contact?topic=Engineering%20Support%20%26%20Services"' in main


def test_one_definition_of_not_enough_data(client):
    f = client.get(f"{API}/floor").json()
    gaps = [u["unit"] for u in f["units"] if u["data_gap"]]
    # the tile counts exactly the units that the filter lists and that carry a badge: every unit with a check that could not run
    assert gaps == [u["unit"] for u in f["units"] if u["insufficient"]] == ["AC-705", "AC-712"]
    assert f["totals"]["insufficient"] == len(gaps)


def test_floor_totals_say_when_they_leave_out_missing_readings(client):
    f = client.get(f"{API}/floor").json()
    t = f["totals"]
    assert t["kwh_is_partial"] and t["partial_units"] == ["AC-705"] and t["missing_minutes"] >= 240
    assert abs(t["kwh"] - sum(u["kwh"] for u in f["units"])) < 0.2  # only received readings are added up


def test_engineer_cases_link_back_to_the_same_alerts_and_data_gaps(client):
    f = client.get(f"{API}/floor").json()
    by_id = {u["unit"]: u for u in f["units"]}
    cases = f["cases"]
    assert [c["unit"] for c in cases] == ["AC-708", "AC-711", "AC-703", "AC-705", "AC-712"]
    for case in cases:
        u = by_id[case["unit"]]
        assert case["coverage_pct"] == u["coverage_pct"]
        assert case["confirmed_fault"] is False and case["next_check"]
        actual = {a["rule_id"]: a["reading"] for a in u["alerts"]}
        actual.update({gap["rule_id"]: gap["reading"] for gap in u["insufficient"]})
        assert all(actual[o["rule_id"]] == o["reading"] for o in case["observations"])
    assert {o["rule_id"] for o in cases[0]["observations"]} == {"R2", "R4"}
    assert cases[3]["review"] == "Restore readings" and by_id["AC-705"]["kwh_is_partial"]


def test_engineering_pages_show_one_case_without_claiming_live_diagnosis(client):
    line = client.get("/solutions/lines/engineering-support-services").text
    suite = client.get("/solutions/suites/building-ac-monitoring").text
    for html in (line, suite):
        assert "AC-708" in html and "No AC hardware is connected" in html
        assert "engineer" in html.lower() and "inspection" in html.lower()
        assert "/solutions/suites/building-ac-monitoring/prototype#AC-708" in html
    assert "ONE CASE RECORD" in line and "DATA MODEL" in line
    assert "Modules and their status" not in suite and "persistent register is Concept" in suite
