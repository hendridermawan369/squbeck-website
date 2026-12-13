"""Render the 1200x630 link-preview images (WhatsApp, LinkedIn, X, Slack).

    python scripts/make_og_images.py

Writes frontend/static/img/og/og-default.jpg and one og-<slug>.jpg per project,
using the project's own screenshot. Needs Playwright with Chromium installed.
Re-run after a project screenshot or title changes.
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.content import catalog  # noqa: E402

STATIC = ROOT / "frontend" / "static"
OUT = STATIC / "img" / "og"

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face {{ font-family: Manrope; src: url("{fonts}/manrope-latin-wght-normal.woff2") format("woff2"); font-weight: 200 800; }}
@font-face {{ font-family: "Public Sans"; src: url("{fonts}/public-sans-latin-500-normal.woff2") format("woff2"); font-weight: 500; }}
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: 1200px; height: 630px; overflow: hidden; background: #F7F7F2; font-family: "Public Sans", sans-serif; color: #15201B; }}
.card {{ position: absolute; inset: 0; display: grid; grid-template-columns: 520px 1fr; }}
.copy {{ padding: 64px 0 56px 64px; display: flex; flex-direction: column; }}
.brand {{ display: flex; align-items: center; gap: 12px; font: 800 26px/1 Manrope; letter-spacing: -.02em; }}
.brand img {{ width: 44px; height: 44px; }}
.kicker {{ margin-top: 54px; display: inline-flex; align-self: flex-start; padding: 9px 16px; border-radius: 999px; background: #E4F4C8; color: #1F4D36; font: 600 19px/1 "Public Sans"; }}
h1 {{ margin-top: 22px; font: 800 {size}px/1.04 Manrope; letter-spacing: -.035em; }}
p {{ margin-top: 20px; font-size: 23px; line-height: 1.35; color: #4A564F; max-width: 25ch; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }}
.foot {{ margin-top: auto; padding-top: 18px; font: 600 20px/1 "Public Sans"; color: #1F4D36; }}
.shot {{ position: relative; margin: 56px -60px 56px 8px; border-radius: 26px; overflow: hidden; background: #1F4D36; box-shadow: 0 30px 60px rgba(21,32,27,.22); }}
.shot img {{ width: 100%; height: 100%; object-fit: cover; object-position: top left; display: block; }}
</style></head><body><div class="card">
<div class="copy">
  <div class="brand"><img src="{logo}" alt="">SQUBECK</div>
  <span class="kicker">{kicker}</span>
  <h1>{title}</h1>
  <p>{text}</p>
  <div class="foot">{foot}</div>
</div>
<div class="shot"><img src="{image}" alt=""></div>
</div></body></html>"""


def page(kicker: str, title: str, text: str, image: str, foot: str) -> str:
    size = 58 if len(title) <= 38 else 50 if len(title) <= 54 else 44
    return PAGE.format(fonts=(STATIC / "fonts").as_uri(), logo=(STATIC / "img/logo/favicon.svg").as_uri(),
                       kicker=html.escape(kicker), title=html.escape(title), text=html.escape(text),
                       image=(STATIC / image.removeprefix("/static/")).as_uri(), foot=html.escape(foot), size=size)


def main() -> None:
    from playwright.sync_api import sync_playwright

    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [("og-default.jpg", page("B2B software studio", "Business systems built around the way you work",
                                    "Modular apps for operations, finance and reporting, with working demos you can open.",
                                    catalog.PROJECT_BY_SLUG[catalog.FLAGSHIP_PROJECTS[0]]["image"], "Open the demos →"))]
    for p in catalog.PROJECTS:
        jobs.append((f"og-{p['slug']}.jpg", page(f"{p['type']} · {p['year']}", p["title"], p["subtitle"] + ".", p["image"],
                                                 "Working demo with synthetic data →" if p.get("demo") else "Case study →")))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        tab = browser.new_page(viewport={"width": 1200, "height": 630})
        tmp = OUT / "_render.html"
        for name, doc in jobs:
            tmp.write_text(doc, encoding="utf-8")  # file:// page, so local fonts and screenshots load
            tab.goto(tmp.as_uri(), wait_until="networkidle")
            tab.evaluate("document.fonts.ready")
            tab.screenshot(path=str(OUT / name), type="jpeg", quality=84)
        browser.close()
        tmp.unlink(missing_ok=True)
    print(f"wrote {len(jobs)} images to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
