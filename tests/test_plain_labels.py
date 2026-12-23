"""Status badges and sample-data wording as a visitor reads them (no browser needed).

The phone menu and the demo drawer are tested by tapping in a real browser: tests/browser/test_mobile_menus.py.
"""
import re

from backend.content import catalog as c


def visible_text(html: str, tables: bool = True) -> str:
    html = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)
    if not tables:  # sample rows from the example workbooks hold values such as "synthetic only"; those are data, not copy
        html = re.sub(r"<table class=\"data\".*?</table>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_suite_status_never_repeats_its_badge():
    for s in c.SUITES:
        st = c.suite_status(s)
        assert c.status_label(st["label"]).lower() not in st["text"].lower(), (s["slug"], st)
        assert "functional demo" not in st["text"].lower()
    hris = c.suite_status(c.SUITE_BY_SLUG["hris"])
    assert re.fullmatch(r"\d+ of \d+ modules can be tried", hris["text"]), hris


def test_solutions_pages_use_plain_distinct_labels(client):
    for url in ["/solutions", "/solutions/suites/hris", "/solutions/suites/building-ac-monitoring",
                "/solutions/lines/engineering-support-services"]:
        text = visible_text(client.get(url).text, tables=False)
        assert "Functional Demo" not in text and "in a functional demo" not in text.lower(), url
        assert "synthetic" not in text.lower(), url
    sol = visible_text(client.get("/solutions").text)
    assert "Interactive demo" in sol and "Concept" in sol
    portfolio = visible_text(client.get("/portfolio").text)
    assert "SQUBECK product" in portfolio and "Own Product" not in portfolio


def test_each_demo_has_one_plain_sample_data_note(client):
    demos = [p["slug"] for p in c.PORTFOLIO_PROJECTS if p.get("demo")]
    assert len(demos) >= 10
    for slug in demos:
        html = client.get(f"/portfolio/{slug}/demo").text
        assert html.count("Demo with sample data") == 1, slug
        assert "synthetic" not in visible_text(html).lower(), slug
        assert "SYNTHETIC DATA" not in html and 'class="watermark"' not in html, slug


def test_hris_note_keeps_every_limit(client):
    note = visible_text(client.get("/portfolio/human-resources-information-system/demo").text)
    for phrase in ("example records, not real people", "The role switch is part of the demo, not a sign-in",
                   "Requests and decisions stay in this browser tab until Reset", "kept for this browser for up to 24 hours",
                   "Employee records, balances and payroll figures never change"):
        assert phrase in note, phrase


def test_distributor_note_says_orders_are_not_real(client):
    note = visible_text(client.get("/portfolio/distributor-ordering-portal/demo").text)
    assert "Orders here are not real transactions" in note
