"""Owner review 21 Dec 2026: plain public names, Building AC Monitoring as a Concept, one layout file per flagship case study."""
import re

import pytest

from backend.content import catalog as c

OLD = re.compile(r"DataBridge|PayFlow|FinSight|ReportPilot|TimeOps|StockIQ|SalesPulse|DocuFlow|ServiceTrack|Workforce360|Work order to cash|Solution Builder")
PAGES = ["/", "/about", "/services", "/how-we-work", "/contact", "/portfolio", "/solutions", "/solution-builder"]


def _visible(html: str) -> str:
    """Text a visitor reads: drop scripts, comments and attribute values (slugs and routes keep their old names)."""
    return re.sub(r"<script.*?</script>|<!--.*?-->|\s[a-z-]+=\"[^\"]*\"", "", html, flags=re.S)


@pytest.mark.parametrize("url", PAGES + [f"/portfolio/{p['slug']}" for p in c.PROJECTS])
def test_no_coined_names_on_public_pages(client, url):
    assert not OLD.findall(_visible(client.get(url).text))


def test_engineering_line_is_building_ac_monitoring_and_honest(client):
    line = c.LINE_BY_SLUG["engineering-support-services"]
    assert line["headline"] == "Building AC Monitoring" and line["demo"] == "/solutions/suites/building-ac-monitoring/prototype"
    assert "engineering-support-services" not in c.PROJECT_BY_SLUG["work-order-to-cash-reconciliation"]["lines"]
    page = client.get("/solutions/lines/engineering-support-services").text
    assert "Building AC Monitoring" in page and "No AC hardware is connected" in page
    main = page.split('id="main"', 1)[1].split("</main>", 1)[0]                   # the site menu lists every flagship; check the page itself
    assert "/portfolio/work-order-to-cash-reconciliation" not in main            # the billing demo is not presented as the AC example
    ac = c.suite_modules(c.SUITE_BY_SLUG["building-ac-monitoring"])           # its own suite since issue #19
    assert ac and ac[0]["status"] == "Concept"  # the unit register; the prototype's working parts are tested in test_ac_prototype.py


@pytest.mark.parametrize("slug,marker", [("human-resources-information-system", "cs-roles"), ("clinic-and-pharmacy-operations", "cs-steps"),
                                         ("distributor-ordering-portal", "cs-rules"), ("work-order-to-cash-reconciliation", "cs-trace")])
def test_each_flagship_has_its_own_layout_and_a_working_demo_link(client, slug, marker):
    html = client.get(f"/portfolio/{slug}").text
    assert marker in html and f'href="/portfolio/{slug}/demo' in html
    others = {"cs-roles", "cs-steps", "cs-rules", "cs-trace"} - {marker}
    assert not any(f'class="{o}' in html or f'class="section section--tight {o}' in html for o in others)
    assert client.get(f"/portfolio/{slug}/demo").status_code == 200


def test_other_projects_keep_the_shared_layout(client):
    html = client.get("/portfolio/finance-cash-and-budget-insight").text
    assert not any(x in html for x in ("cs-roles", "cs-steps", "cs-rules", "cs-trace")) and "Context and problem" in html


def test_portfolio_filters_are_business_areas_and_old_links_still_work(client):
    assert all(set(p["categories"]) <= set(c.PORTFOLIO_CATEGORIES) for p in c.PROJECTS)
    old = client.get("/portfolio?category=Human Capital Information System").text
    assert 'aria-current="true">HR (' in old
