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
    assert work.count('class="flag-card"') == len(catalog.FLAGSHIP_PROJECTS) == 4
    assert f"See all {len(catalog.PROJECTS)} projects" in work
    for slug in catalog.FLAGSHIP_PROJECTS:
        info = catalog.FLAGSHIP_INFO[slug]
        assert info["problem"] and info["role"] and info["try"]
        assert f"/portfolio/{slug}/demo" in work
    portfolio = client.get("/portfolio").text
    assert portfolio.count('class="flag-card"') == 4
    assert portfolio.count('class="project-card"') == len(catalog.PROJECTS)
    assert client.get("/portfolio?category=Events").text.count('class="flag-card"') == 0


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
