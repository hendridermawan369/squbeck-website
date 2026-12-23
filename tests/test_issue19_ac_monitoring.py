"""Issue #19 (owner review, 21 Dec 2026): Building AC Monitoring is its own Concept, separate from the field service and
billing demos; the Portfolio shows work sooner; the AC page has its own call to action; the HRIS demo states what is kept."""
import re

from backend.content import catalog as c
from conftest import builder_payload


def _main(html: str) -> str:
    """The page body without the site menu and footer, which list every business line and flagship demo."""
    return html.split('id="main"', 1)[1].split("</main>", 1)[0]


PROTO = "/solutions/suites/building-ac-monitoring/prototype"


def test_ac_line_points_only_to_its_own_suite_and_prototype():
    # 22 Dec 2026 brief: a one-floor prototype on example readings now runs; only its working parts changed status
    line = c.LINE_BY_SLUG["engineering-support-services"]
    assert line["suites"] == ["building-ac-monitoring"] and line["demo"] == PROTO
    ac = c.SUITE_BY_SLUG["building-ac-monitoring"]
    mods = {m["name"]: m for m in c.suite_modules(ac)}
    assert mods["Building & AC Unit Register"]["status"] == "Concept" and not mods["Building & AC Unit Register"]["evidence"]
    for name in ("Run Status & Electricity Use", "Estimated Energy Cost", "Unusual Pattern Alerts", "Inspection Guide & Maintenance Record"):
        assert mods[name]["status"] == c.FD and mods[name]["evidence"] == PROTO, name
    # The working field-service and billing modules live elsewhere and are not part of the AC line
    eng = c.SUITE_BY_SLUG["engineering"]
    assert eng["name"] == "Field Service & Billing" and c.suite_status(eng)["label"] == c.FD
    assert not any("AC" in m["name"] for m in c.suite_modules(eng))
    for p in c.PROJECTS:
        assert "building-ac-monitoring" not in p["suites"] and "engineering-support-services" not in p["lines"], p["slug"]


def test_ac_pages_point_to_the_prototype_and_no_portfolio_demo(client):
    for url in ("/solutions/lines/engineering-support-services", "/solutions/suites/building-ac-monitoring"):
        main = _main(client.get(url).text)
        assert f'href="{PROTO}' in main and "Functional Demo" not in main, url
        assert "No AC hardware is connected" in main or "no AC hardware is connected" in main, url
        assert not re.search(r'href="/portfolio/[^"]+/demo', main), url
        assert "/solutions/suites/engineering\"" not in main, url
        assert "Tell me which part of the work is late" not in main, url
        assert "Tell me what you need to monitor across your AC units." in main, url
        # the call to action keeps the line as the contact topic
        assert 'href="/contact?topic=Engineering%20Support%20%26%20Services"' in main, url
    line = _main(client.get("/solutions/lines/engineering-support-services").text)
    assert "cannot prove which part has failed" in line and "are separate projects" in line
    suite = _main(client.get("/solutions/suites/building-ac-monitoring").text)
    assert "Concept" in suite  # the unit register is still a concept


def test_field_service_suite_says_it_is_not_ac_monitoring(client):
    main = _main(client.get("/solutions/suites/engineering").text)
    assert "Field Service &amp; Billing" in main and "do not monitor AC units" in main and "Building AC Monitoring" in main


def test_contact_preselects_the_line_from_the_ac_cta(client):
    html = client.get("/contact?topic=Engineering%20Support%20%26%20Services").text
    assert "<option selected>Engineering Support &amp; Services</option>" in html


def test_ac_line_metadata_names_the_concept(client):
    html = client.get("/solutions/lines/engineering-support-services").text
    title = re.search(r"<title>(.*?)</title>", html).group(1)
    assert "Building AC Monitoring" in title
    desc = re.search(r'name="description" content="([^"]*)"', html).group(1)
    assert "prototype on example readings" in desc and "No hardware is connected" in desc


def test_solutions_counts_follow_the_catalog(client):
    html = client.get("/solutions").text
    assert f"{len(c.SUITES)} business suites" in html and "/solutions/suites/building-ac-monitoring" in html


def test_portfolio_head_is_compact_and_keeps_the_count_explanation(client):
    html = client.get("/portfolio").text
    assert 'class="ed-head" data-variant="compact"' in html and "wk-grid--portfolio" in html
    n = c.COUNTS
    assert (f"{n['portfolio_entries']} entries: {n['portfolio_demo_entries']} demos on sample data" in html
            and f"so {n['demos']} demos run in all" in html)
    # the first card (name and open link) follows the filters directly
    first = html.split("wk-grid--portfolio", 1)[1]
    assert first.index("/portfolio/human-resources-information-system/demo") < 800


def test_hris_case_study_states_what_can_be_tried_and_what_is_kept(client):
    p = c.PROJECT_BY_SLUG["human-resources-information-system"]
    assert "Read-only except report approval" not in p["constraints"]
    html = client.get("/portfolio/human-resources-information-system").text
    assert "Read-only except report approval" not in html
    for phrase in ("kept only in your browser tab", "not a sign-in", "for up to 24 hours", "never change"):
        assert phrase in html, phrase
    demo = client.get("/portfolio/human-resources-information-system/demo").text
    assert "Requests and decisions stay in this browser tab until Reset" in demo


def test_old_ac_module_ids_from_saved_drafts_still_work(client):
    old = "engineering:unusual-pattern-alerts"
    assert old in c.MODULE_ALIASES and old not in c.MODULE_IDS
    p = builder_payload()
    p["selection"]["modules"] = ["engineering:work-orders", old]
    r = client.post("/api/v1/briefs/preview", json=p)
    assert r.status_code == 200, r.text
    md = r.json()["markdown"]
    assert "**Building AC Monitoring**" in md and "Unusual Pattern Alerts — current status: Functional Demo" in md
    assert "**Field Service & Billing**" in md


def test_builder_hero_counts_suites_from_the_catalog(client):
    # review on PR #20: the builder still said 17 after the AC suite became the 18th
    html = client.get("/solution-builder").text
    assert re.search(rf">\s*{len(c.SUITES)}\s*(?:<[^>]*>\s*)+suites to mix", html), "builder hero must show the catalog suite count"
    assert not re.search(r">\s*17\s*(?:<[^>]*>\s*)+suites to mix", html)
