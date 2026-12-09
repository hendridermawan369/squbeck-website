"""Render the site's landscape imagery (original, procedurally generated, no third-party photos).

    python scripts/render_landscapes.py
Writes frontend/static/img/photos/{hero,fields}.jpg. Replace them with licensed photographs
of the same size if preferred (see DESIGN.md §2).
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "frontend" / "static" / "img" / "photos"
rng = np.random.default_rng(7)


def noise(h, w, scale, octaves=4):
    out = np.zeros((h, w))
    amp = 1.0
    for o in range(octaves):
        s = max(2, int(scale / (2 ** o)))
        small = rng.random((h // s + 2, w // s + 2))
        im = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        out += amp * (np.asarray(im) / 255.0)
        amp *= 0.5
    return out / out.max()


def lerp(a, b, t):
    return a + (b - a) * t[..., None]


def render(w, h, mood, path, tree=True):
    y, x = np.mgrid[0:h, 0:w].astype(float)
    sky_top, sky_bot = (np.array([150, 160, 160]), np.array([206, 214, 210])) if mood == "day" else (np.array([60, 82, 74]), np.array([170, 186, 170]))
    img = lerp(sky_top, sky_bot, (y / h) ** 0.8)
    img += (noise(h, w, 220, 3)[..., None] - 0.5) * 14  # soft clouds
    layers = [  # (horizon fraction, amplitude, frequency, phase, colour far->near)
        (0.50, 0.05, 1.3, 0.2, (118, 150, 132)),
        (0.58, 0.06, 1.7, 1.4, (86, 128, 102)),
        (0.68, 0.07, 1.1, 2.6, (58, 104, 76)),
        (0.80, 0.06, 1.5, 4.1, (36, 80, 54)),
    ]
    if mood != "day":
        layers = [(a, b, c, d, tuple(int(v * 0.85) for v in col)) for a, b, c, d, col in layers]
    for i, (base, amp, freq, ph, col) in enumerate(layers):
        ridge = h * (base - amp * np.sin(x[0] / w * np.pi * freq + ph) - 0.02 * np.sin(x[0] / w * 9 + ph))
        mask = y > ridge[None, :]
        depth = np.clip((y - ridge[None, :]) / (h * 0.35), 0, 1)
        # furrow lines that curve with the hill
        furrows = 0.5 + 0.5 * np.sin((y - ridge[None, :]) * (0.35 + i * 0.12) + np.sin(x / w * 6 + i) * 6)
        shade = np.array(col) * (0.9 + 0.18 * furrows[..., None] * (0.3 + depth[..., None])) * (1 - 0.18 * depth[..., None])
        haze = np.clip(1 - i * 0.28, 0, 1) * 0.35
        shade = shade * (1 - haze) + sky_bot * haze
        img = np.where(mask[..., None], shade, img)
        if tree and i == 1:
            cx, cy, r = w * 0.52, h * 0.47, h * 0.2
            for _ in range(900):  # crown from overlapping leaf clusters
                a, d = rng.uniform(0, 2 * np.pi), r * np.sqrt(rng.uniform(0, 1))
                px, py = cx + d * np.cos(a) * 1.15, cy + d * np.sin(a) * 0.85 - r * 0.25
                rr = rng.uniform(4, 13) * h / 900
                yy0, yy1, xx0, xx1 = int(py - rr), int(py + rr) + 1, int(px - rr), int(px + rr) + 1
                sub = (slice(max(yy0, 0), min(yy1, h)), slice(max(xx0, 0), min(xx1, w)))
                m = (y[sub] - py) ** 2 + (x[sub] - px) ** 2 < rr ** 2
                light = 0.75 + 0.5 * (1 - (py - (cy - r)) / (2 * r)) + rng.uniform(-0.1, 0.1)
                img[sub][m] = np.array([34, 74, 44]) * light
            trunk = (np.abs(x - cx) < h * 0.012 + (y - cy) * 0.02) & (y > cy) & (y < cy + r * 0.95)
            img[trunk] = np.array([40, 44, 34])
    img += (rng.normal(0, 4, (h, w, 1)))  # film grain
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / path, quality=82, optimize=True, progressive=True)
    print(OUT / path, im.size)


render(1920, 1080, "day", "hero.jpg", tree=False)
render(1600, 900, "dusk", "fields.jpg", tree=False)
rng = np.random.default_rng(21)
render(1600, 1280, "day", "mist.jpg", tree=False)
rng = np.random.default_rng(42)
render(1600, 1280, "dusk", "valley.jpg", tree=False)
