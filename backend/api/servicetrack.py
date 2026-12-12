"""ServiceTrack demo API: open queue with live SLA clocks, compliance for September, breaches and dispatch suggestions.
"Now" is 30 Sep 2026 15:00. Calendar settings and dispatcher assignments come from the browser session."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..modules import datasets as DS
from ..modules.servicetrack import sla as S
from . import demos

router = APIRouter(prefix="/api/v1/demos/servicetrack", tags=["demos"])
NOW = datetime(2026, 9, 30, 15, 0)


@lru_cache(maxsize=1)
def source():
    sites = {s["site_id"]: s for s in demos._rows("SELECT * FROM st_sites")}
    techs = {t["technician_id"]: t for t in demos._rows("SELECT * FROM st_technicians")}
    ev = defaultdict(list)
    for e in demos._rows("SELECT * FROM st_events"):
        ev[e["ticket_id"]].append(e)
    return demos._rows("SELECT * FROM st_tickets ORDER BY created_at"), sites, techs, ev


class CalendarIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_hour: int = Field(8, ge=0, le=12)
    end_hour: int = Field(17, ge=13, le=24)
    saturday: bool = True
    p1_24x7: bool = True
    pauses_stop_clock: bool = True
    at_risk_pct: int = Field(75, ge=50, le=95)


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    calendar: CalendarIn = CalendarIn()
    assignments: dict[str, str] = Field(default_factory=dict, max_length=100)


def evaluate_all(body: RunIn) -> list[dict]:
    tickets, sites, techs, ev = source()
    cal = S.Calendar(**body.calendar.model_dump())
    out = []
    for t in tickets:
        site = sites[t["site_id"]]
        tech = t["technician_id"] or body.assignments.get(t["ticket_id"])
        if tech and tech not in techs:
            raise HTTPException(422, "Unknown technician.")
        r = S.evaluate(t, site["tier"], ev[t["ticket_id"]], NOW, cal)
        out.append({**t, **r, "technician_id": tech, "technician": techs[tech]["technician_name"] if tech else None, "customer": site["customer_name"],
                    "site": site["site_name"], "area": site["area"], "tier": site["tier"],
                    "queue_status": t["status"] if t["status"] != "New" or not tech else "Assigned"})
    return out


@router.post("/run")
def run(body: RunIn):
    rows = evaluate_all(body)
    open_ = [r for r in rows if not r["resolved"]]
    closed = [r for r in rows if r["resolved"]]
    met = sum(r["sla_state"] == "Met" for r in closed)
    by_p = defaultdict(lambda: [0, 0])
    for r in closed:
        by_p[r["priority"]][0] += r["sla_state"] == "Met"; by_p[r["priority"]][1] += 1
    states = Counter(r["sla_state"] for r in open_)
    tiles = [DS.tile("SLA met in September", f"{met / (len(closed) or 1) * 100:.1f}%", f"{met} of {len(closed)} resolved tickets", "lime"),
             DS.tile("Open tickets", f"{len(open_)}", f"{states.get('At risk', 0)} at risk · {states.get('Breached', 0)} breached", "warn" if states.get("Breached") else ""),
             DS.tile("Unassigned", f"{sum(1 for r in open_ if not r['technician_id'])}", "waiting for dispatch", "warn" if any(not r['technician_id'] for r in open_) else ""),
             DS.tile("Median resolution", f"{sorted(r['resolution_h'] for r in closed)[len(closed) // 2]:.1f} h" if closed else "–", "business hours, after pauses")]
    charts = [DS.hbars("SLA met by priority, September (%)", [{"label": p, "value": round(v[0] / v[1] * 100, 1)} for p, v in sorted(by_p.items())]),
              DS.hbars("Open tickets by SLA state", [{"label": k, "value": states.get(k, 0)} for k in ("On track", "At risk", "Breached")])]
    tickets, sites, techs, _ = source()
    load = Counter(r["technician_id"] for r in open_ if r["technician_id"])
    return {"tiles": tiles, "charts": charts, "open": sorted(open_, key=lambda r: -r["pct_used"]),
            "closed": len(closed), "missed": [r for r in closed if r["sla_state"] == "Missed"],
            "technicians": [{**t, "open": load.get(t["technician_id"], 0)} for t in techs.values()]}


@router.post("/dispatch/{ticket_id}")
def dispatch(ticket_id: str, body: RunIn):
    rows = {r["ticket_id"]: r for r in evaluate_all(body)}
    t = rows.get(ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found.")
    _, _, techs, _ = source()
    load = Counter(r["technician_id"] for r in rows.values() if not r["resolved"] and r["technician_id"])
    cands = []
    for tech in techs.values():
        if t["skill"] not in tech["skills"].split(","):
            continue
        score, why = 50, [f"skilled in {t['skill']}"]
        if tech["home_area"] == t["area"]:
            score += 25; why.append(f"based in {t['area']}")
        score -= 10 * load.get(tech["technician_id"], 0)
        why.append(f"{load.get(tech['technician_id'], 0)} open job(s)")
        cands.append({"technician_id": tech["technician_id"], "technician_name": tech["technician_name"], "home_area": tech["home_area"],
                      "skills": tech["skills"], "open": load.get(tech["technician_id"], 0), "score": score, "reason": " · ".join(why)})
    cands.sort(key=lambda c: (-c["score"], c["technician_id"]))
    return {"ticket": t, "candidates": cands[:4]}


@router.post("/history")
def history(body: RunIn):
    rows = [r for r in evaluate_all(body) if r["resolved"]]
    tier = defaultdict(lambda: [0, 0])
    for r in rows:
        tier[r["tier"]][0] += r["sla_state"] == "Met"; tier[r["tier"]][1] += 1
    return {"items": sorted(rows, key=lambda r: r["created_at"], reverse=True),
            "by_tier": [{"label": k, "value": round(v[0] / v[1] * 100, 1)} for k, v in sorted(tier.items())],
            "by_skill": DS.by([r for r in rows if r["sla_state"] == "Missed"], "skill")}
