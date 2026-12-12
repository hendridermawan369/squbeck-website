"""Shared shape for read-only demo module views.

Every view returns:
{period, periods, group: {key, label, options}|None, statuses, tiles, charts, columns, total, page, size, items}
so one front-end component (frontend/static/js/demos/datasets.js) renders any module: filters, KPI tiles, two D3 charts
and a paged table. Column kinds: text, num, money, date, status, ref (a clickable id that opens a detail panel).
"""
from __future__ import annotations

from collections import defaultdict


def C(key: str, label: str, kind: str = "text") -> dict:
    return {"key": key, "label": label, "kind": kind, "num": kind in ("num", "money")}


def tile(label, value, sub="", tone="") -> dict:
    return {"label": label, "value": value, "sub": sub, "tone": tone}


def usd(v: float, decimals: int = 0) -> str:
    return f"{'−' if v < 0 else ''}USD {abs(v):,.{decimals}f}"


def by(rows, key, val=None, top=None) -> list[dict]:
    c = defaultdict(float)
    for r in rows:
        c[r[key]] += (r[val] or 0) if val else 1
    out = [{"label": k, "value": round(v, 2)} for k, v in sorted(c.items(), key=lambda kv: -kv[1])]
    return out[:top] if top else out


def hbars(title, items, tone: str | None = None) -> dict:
    """tone: None (forest; negative values amber), "warn" (all amber: problems), "invert" (positive amber: overspend)."""
    return {"type": "hbars", "title": title, "items": items, "tone": tone}


def bars(title, labels, series) -> dict:
    return {"type": "bars", "title": title, "labels": labels, "series": series}


def area(title, labels, series) -> dict:
    return {"type": "area", "title": title, "labels": labels, "series": series}


def serve(rows: list[dict], columns: list[dict], tiles: list[dict], charts: list[dict], *, page: int, size: int,
          q: str | None = None, q_keys: tuple = (), status: str | None = None, status_key: str = "status",
          group: str | None = None, group_key: str | None = None, group_label: str | None = None,
          period: str | None = None, periods: list[str] | None = None) -> dict:
    """Filter by group/status/search, then page. Tiles and charts are computed by the caller on the unpaged rows."""
    group_meta = None
    if group_key:
        group_meta = {"key": group_key, "label": group_label or group_key, "options": sorted({str(r[group_key]) for r in rows if r.get(group_key)})}
        if group:
            rows = [r for r in rows if str(r.get(group_key)) == group]
    statuses = sorted({r[status_key] for r in rows if r.get(status_key)}) if rows and status_key in rows[0] else []
    if status:
        rows = [r for r in rows if r.get(status_key) == status]
    if q:
        ql = q.lower().strip()[:60]
        rows = [r for r in rows if any(ql in str(r.get(k, "")).lower() for k in q_keys)]
    start = (page - 1) * size
    return {"period": period, "periods": periods, "group": group_meta, "statuses": statuses, "tiles": tiles, "charts": charts,
            "columns": columns, "total": len(rows), "page": page, "size": size,
            "items": [{c["key"]: r.get(c["key"]) for c in columns} for r in rows[start:start + size]]}
