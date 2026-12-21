"""Mobile layout and link-preview (WhatsApp, LinkedIn, X) behaviour."""
import dataclasses
import re
from pathlib import Path

from backend.web.pages import templates

from backend.config import settings
from backend.content import catalog

OG_DIR = Path(__file__).resolve().parents[1] / "frontend" / "static" / "img" / "og"


def meta(html: str, key: str) -> str | None:
    m = re.search(rf'<meta (?:property|name)="{re.escape(key)}" content="([^"]*)"', html)
    return m.group(1) if m else None


def test_home_has_a_full_link_preview(client):
    html = client.get("/").text
    assert meta(html, "og:title").startswith("SQUBECK · ")
    assert meta(html, "og:image").endswith("/static/img/og/og-default.jpg")
    assert meta(html, "og:image:width") == "1200" and meta(html, "og:image:height") == "630"
    assert meta(html, "twitter:card") == "summary_large_image"
    assert meta(html, "og:url").endswith("/") and meta(html, "og:site_name") == "SQUBECK"
    assert client.get("/static/img/og/og-default.jpg").status_code == 200


def test_every_project_shares_its_own_screenshot(client):
    for p in catalog.PROJECTS:
        assert (OG_DIR / f"og-{p['slug']}.jpg").is_file(), f"run scripts/make_og_images.py for {p['slug']}"
        html = client.get(f"/portfolio/{p['slug']}").text
        assert meta(html, "og:image").endswith(f"/static/img/og/og-{p['slug']}.jpg")
        assert meta(html, "og:title") == f"{p['title']} · SQUBECK".replace("&", "&amp;")


def test_home_and_portfolio_lead_with_four_flagships(client):
    html = client.get("/").text
    work = html.split('id="work-h"')[1].split("</section>")[0]
    assert work.count('class="flag-card ') == len(catalog.FLAGSHIP_PROJECTS) == 4
    assert f"See all {len(catalog.PORTFOLIO_PROJECTS)} projects" in work
    for slug in catalog.FLAGSHIP_PROJECTS:
        info = catalog.FLAGSHIP_INFO[slug]
        assert info["problem"] and info["role"] and info["try"]
        assert f"/portfolio/{slug}/demo" in work
    portfolio = client.get("/portfolio").text
    assert portfolio.count('class="flag-card ed-feature ') == 4
    assert portfolio.count('class="project-card ed-tile ') == len(catalog.PORTFOLIO_PROJECTS)
    assert client.get("/portfolio?category=Events").text.count('class="flag-card ed-feature ') == 0


def test_whatsapp_button_only_appears_when_a_number_is_configured(client, monkeypatch):
    g = templates.env.globals
    monkeypatch.setitem(g, "settings", dataclasses.replace(settings, whatsapp_number=None))
    assert "wa.me/" not in client.get("/").text
    monkeypatch.setitem(g, "settings", dataclasses.replace(settings, whatsapp_number="6200000000000"))
    html = client.get("/contact").text
    assert 'class="wa-float" href="https://wa.me/6200000000000?text=' in html
    assert "Prefer WhatsApp?" in html


def test_whatsapp_number_is_read_as_digits_only(monkeypatch):
    from backend.config import Settings
    monkeypatch.setenv("WHATSAPP_NUMBER", "+62 812-0000-0000")
    assert Settings().whatsapp_number == "6281200000000"
    monkeypatch.setenv("WHATSAPP_NUMBER", "call me")
    assert Settings().whatsapp_number is None


def test_editorial_pages_have_one_h1_and_no_side_card(client):
    import re
    for path in ("/about", "/services", "/portfolio"):
        html = client.get(path).text
        assert len(re.findall(r"<h1[ >]", html)) == 1, path
        assert 'class="ed-head"' in html and "page-visual" not in html, path
    services = client.get("/services").text
    for s in catalog.SERVICES:  # the index links to every service entry
        assert f'href="#{s["slug"]}"' in services and f'id="{s["slug"]}"' in services


def test_motion_never_hides_content():
    from pathlib import Path
    css = (Path(__file__).resolve().parents[1] / "frontend" / "static" / "css" / "polish.css").read_text()
    rise = css.split("@keyframes rise")[1].split("}")[0]
    assert "opacity" not in rise
    reveal = css.split("html.js .reveal {")[1].split("}")[0]
    assert "opacity" not in reveal


def test_hris_is_one_portfolio_entry(client):
    """The HR demos are listed as modules of one HRIS entry, and every one of them still opens."""
    hris = catalog.PROJECT_BY_SLUG["human-resources-information-system"]
    listed = client.get("/portfolio?category=Human Capital Information System").text
    assert listed.count('class="project-card ed-tile ') == 1
    for slug in catalog.HRIS_PARTS:
        assert slug in hris["parts"] and catalog.PROJECT_BY_SLUG[slug]["part_of"] == hris["slug"]
        assert f"/portfolio/{slug}/demo" in listed
        assert client.get(f"/portfolio/{slug}/demo").status_code == 200
        assert f'href="/portfolio/{hris["slug"]}"' in client.get(f"/portfolio/{slug}").text
