import re

from backend.content import catalog as c


def test_every_internal_link_resolves(client):
    """Crawl the public site from the home page and follow every internal href."""
    seen, queue, broken = set(), ["/"], []
    while queue:
        url = queue.pop()
        if url in seen:
            continue
        seen.add(url)
        r = client.get(url, headers={"Accept": "text/html"})
        if r.status_code != 200:
            broken.append((url, r.status_code))
            continue
        if "text/html" not in r.headers.get("content-type", ""):
            continue
        for href in re.findall(r'href="(/[^"#]*)', r.text):
            href = href.replace("&amp;", "&")
            if href.startswith(("/static/", "/api/")) or href in seen:
                continue
            queue.append(href)
    assert not broken, broken
    assert len(seen) > 45


def test_counts_and_honest_statuses(client):
    assert len(c.SUITES) == 18 and len(c.CAPABILITIES) == 10 and len(c.BUSINESS_LINES) == 4
    html = client.get("/solutions").text
    for s in c.SUITES:
        assert f'/solutions/suites/{s["slug"]}' in html
    # Only modules with a working demo route may claim Functional Demo.
    for s in c.SUITES:
        for m in c.suite_modules(s):
            assert m["status"] in c.STATUSES
            if m["status"] != "Concept":
                assert m["evidence"] and client.get(m["evidence"]).status_code == 200
    for layer in c.LAYERS:
        if layer["name"] in ("AI Agent", "Agentic AI", "WhatsApp"):
            assert layer["status"] == "Concept"
        if layer["name"] == "MCP":  # endpoint exists (Phase 7) but has not been used with a client's AI host
            assert layer["status"] in ("Concept", "In Development") and "has not been used" in layer["note"]


def test_portfolio_only_lists_projects_with_real_demos_and_images(client):
    html = client.get("/portfolio").text
    for p in c.PROJECTS:
        assert p["type"] in ("Independent Demo", "Client Work", "Own Product")
        assert client.get(p["image"]).status_code == 200
        if p["demo"]:
            assert f'/portfolio/{p["slug"]}/demo' in html
        if p["type"] != "Client Work":
            assert "client" not in p["outcome"].lower() or "not a client project" in p["outcome"].lower() or p["type"] == "Own Product"
    for cat in c.PORTFOLIO_CATEGORIES:
        listed = client.get(f"/portfolio?category={cat}").text
        assert "No published projects in" not in listed, cat
    assert client.get("/portfolio/squbeck-company-website/demo").status_code == 404
    assert client.get("/portfolio/does-not-exist/demo").status_code == 404


def test_no_fabricated_social_proof(client):
    text = " ".join(client.get(u).text.lower() for u in ["/", "/about", "/services", "/portfolio"])
    for banned in ["what our clients say", "trusted by", "clients worldwide", "award", "revolutionary", "cutting-edge", "seamless", "unlock"]:
        assert banned not in text, banned


def test_404_page_and_json_404(client):
    r = client.get("/nope", headers={"Accept": "text/html"})
    assert r.status_code == 404 and "This page does not exist" in r.text
    assert client.get("/api/v1/nope").json()["detail"] == "Not Found"
