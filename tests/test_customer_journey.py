"""The paths a prospective client takes: About -> demo / Contact, Services -> Contact topic,
case study -> Contact with project context, and counts that agree on every page."""
import html
import re
from urllib.parse import quote

from backend.content import catalog as c


def _get(client, url):
    r = client.get(url, headers={"Accept": "text/html"})
    assert r.status_code == 200, (url, r.status_code)
    return html.unescape(r.text)


def test_public_counts_come_from_one_place_and_add_up():
    n = c.COUNTS
    assert n["demos"] == sum(1 for p in c.PROJECTS if p.get("demo"))
    assert n["portfolio_entries"] == len(c.PORTFOLIO_PROJECTS)
    assert n["portfolio_demo_entries"] + n["bundled_demos"] == n["demos"]
    assert n["modules_demo"] + n["modules_concept"] <= n["modules"] == c.MODULE_COUNT
    for k in ("portfolio_demo_entries", "bundled_demos", "demos", "own_products"):
        assert str(n[k]) in c.COUNTS_NOTE


def test_pages_show_the_same_counts(client):
    n = c.COUNTS
    home = _get(client, "/")
    assert f"See all {n['portfolio_entries']} projects and {n['demos']} demos" in home
    assert f"All {n['portfolio_entries']} projects and {n['demos']} working demos" in home  # menu
    port = _get(client, "/portfolio")
    assert f"{n['demos']} working demos" in port and f"All ({n['portfolio_entries']})" in port
    sol = _get(client, "/solutions")
    assert f"{n['modules_demo']} of {n['modules']} modules" in sol and 'id="status"' in sol
    about = _get(client, "/about")
    assert f"All {n['demos']} demos" in about
    assert f"{n['modules_demo']} of {n['modules']} modules" not in about  # the module count lives on Solutions


def test_about_offers_a_demo_and_a_conversation_near_the_introduction(client):
    about = _get(client, "/about")
    head = about.split('id="founder-h"')[0]
    demo = re.search(r'href="([^"]+)">Explore a working demo', head)
    talk = re.search(r'href="([^"]+)">Discuss your workflow', head)
    assert demo and talk
    assert demo.group(1).endswith("/demo") and talk.group(1).startswith("/contact")
    for url in (demo.group(1), talk.group(1), *(f"/portfolio/{s}/demo" for s in c.ABOUT_PROOF)):
        _get(client, url)
    for slug in c.ABOUT_PROOF:
        assert c.FLAGSHIP_INFO[slug]["try"] in about
    assert "What SQUBECK is, and is not" not in about


def test_contact_keeps_topic_and_project_context(client):
    for s in c.SERVICES:
        page = _get(client, f"/contact?topic={quote(s['name'])}")
        assert f"<option selected>{s['name']}</option>" in page, s["name"]
    assert "<option selected>" not in _get(client, "/contact?topic=Something%20else")
    slug = "work-order-to-cash-reconciliation"
    page = _get(client, f"/contact?project={slug}")
    assert f'name="project" value="{slug}"' in page and "You came from" in page
    assert "Four fields" not in page and 'name="consent"' in page


def test_services_links_land_on_a_matching_topic(client):
    services = _get(client, "/services")
    topics = re.findall(r'href="/contact\?topic=([^"]+)"', services)
    assert len(topics) >= len(c.SERVICES)
    names = {x["name"] for x in (*c.BUSINESS_LINES, *c.SERVICES)}
    from urllib.parse import unquote_plus
    assert all(unquote_plus(t) in names for t in topics)
    assert 'id="start"' in services


def test_ninety_day_outline_is_marked_as_an_example(client):
    page = _get(client, "/how-we-work")
    first = page.index("90-day outline")
    assert "Illustrative" in page[first - 40: first + 10]
    assert 'id="pilot"' in page
