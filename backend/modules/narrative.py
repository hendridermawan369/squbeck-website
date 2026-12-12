"""Management narratives from facts.

The rules-based writer turns a list of facts (value, optional comparison, which direction is good) into a headline and
bullets. Every number it prints is formatted from the facts, so the text can be traced back to the figures.

Optional AI rewrite: when NARRATIVE_AI is on and ANTHROPIC_API_KEY is set, the rules-based draft is sent to the model to
be rewritten as prose. The answer is accepted only if every number in it already appears in the draft; otherwise the
draft is returned with the reason. Nothing is sent when the setting is off (the default, and the setting on this site).
"""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Callable

from ..config import settings

NUM = re.compile(r"(?<![\w.])[-−]?\d[\d,]*(?:\.\d+)?")


def fact(key: str, label: str, value: float, *, unit: str = "num", prev: float | None = None, prev_label: str = "last month",
         weight: int = 1, good: str | None = "up", note: str = "") -> dict:
    return {"key": key, "label": label, "value": value, "unit": unit, "prev": prev, "prev_label": prev_label, "weight": weight, "good": good, "note": note}


def fmt(v: float, unit: str) -> str:
    sign = "−" if v < 0 else ""
    a = abs(v)
    if unit == "usd":
        return f"{sign}USD {a / 1e6:,.2f} M" if a >= 1e6 else f"{sign}USD {a / 1e3:,.1f} k" if a >= 1e4 else f"{sign}USD {a:,.0f}"
    if unit == "pct":
        return f"{sign}{a:.1f}%"
    if unit == "hours":
        return f"{sign}{a:,.1f} h"
    if unit == "count":
        return f"{sign}{a:,.0f}"
    return f"{sign}{a:,.2f}".rstrip("0").rstrip(".") if a % 1 else f"{sign}{a:,.0f}"


def sentence(f: dict) -> str:
    s = f"{f['label']}: {fmt(f['value'], f['unit'])}"
    if f["prev"] not in (None, 0):
        ch = f["value"] - f["prev"]
        pct = ch / abs(f["prev"]) * 100
        if abs(pct) < 0.05:
            s += f", unchanged from {f['prev_label']}"
        else:
            verdict = ""
            if f["good"] in ("up", "down"):
                better = (ch > 0) == (f["good"] == "up")
                verdict = " (favourable)" if better else " (unfavourable)"
            s += f", {'up' if ch > 0 else 'down'} {fmt(abs(ch), f['unit'])} or {abs(pct):.1f}% on {f['prev_label']}{verdict}"
    if f["note"]:
        s += f"; {f['note']}"
    return s + "."


def rules(facts: list[dict], title: str) -> dict:
    ordered = sorted(facts, key=lambda f: (-f["weight"], -(abs((f["value"] - f["prev"]) / f["prev"]) if f["prev"] else 0)))
    top = [f for f in ordered if f["weight"] >= 3][:3] or ordered[:2]
    headline = "; ".join(f"{f['label'].lower() if i else f['label']} {fmt(f['value'], f['unit'])}" for i, f in enumerate(top)) + "."
    return {"title": title, "headline": headline, "bullets": [sentence(f) for f in ordered], "method": "rules", "model": None, "note": None}


def numbers(text: str) -> set[str]:
    return {n.replace(",", "").replace("−", "-").rstrip(".") for n in NUM.findall(text)}


def _anthropic(prompt: str) -> str:
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", method="POST", data=json.dumps({
        "model": settings.narrative_model, "max_tokens": 600,
        "messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"x-api-key": settings.anthropic_api_key or "", "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (fixed https URL)
        body = json.loads(r.read())
    return "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text").strip()


def write(facts: list[dict], title: str, provider: Callable[[str], str] | None = None) -> dict:
    """Rules-based narrative, optionally rewritten by a model with a number check. ``provider`` replaces the API in tests."""
    draft = rules(facts, title)
    if provider is None:
        if not (settings.narrative_ai and settings.anthropic_api_key):
            return draft
        provider = _anthropic
    source = draft["headline"] + "\n" + "\n".join(draft["bullets"])
    prompt = ("Rewrite these management-report facts as one short paragraph (at most 90 words) for a busy manager. "
              "Use only the numbers exactly as written below, add no new numbers, dates, causes or advice, and keep favourable/unfavourable "
              "judgements as stated.\n\n" + source)
    try:
        text = provider(prompt)
    except Exception as e:  # network, quota, timeout: the draft stands
        return {**draft, "note": f"AI rewrite unavailable ({type(e).__name__}); rules-based text shown."}
    extra = numbers(text) - numbers(source)
    if not text or extra:
        return {**draft, "note": f"AI rewrite rejected: it contained numbers not in the facts ({', '.join(sorted(extra)[:3])})." if extra else "AI rewrite was empty."}
    return {**draft, "method": "ai", "model": settings.narrative_model, "paragraph": text, "note": "AI-written; every number checked against the facts."}
