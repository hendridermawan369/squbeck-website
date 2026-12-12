"""ServiceTrack SLA clocks on a business calendar with approved pauses.

Targets are in business hours (P1 can run on a 24x7 clock). Time while a ticket waits for the customer does not count
when pauses are allowed. A clock is On track below the at-risk threshold, At risk from it, Breached at 100%;
escalation L1 at the at-risk threshold, L2 at 100% (service manager), L3 at 150% (account manager).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

TARGETS = {"P1": (1, 4), "P2": (2, 8), "P3": (4, 24), "P4": (8, 40)}   # response, resolution (hours)
TIER_FACTOR = {"Gold": 1.0, "Silver": 1.25, "Standard": 1.5}


@dataclass(frozen=True)
class Calendar:
    start_hour: int = 8
    end_hour: int = 17
    saturday: bool = True
    p1_24x7: bool = True
    pauses_stop_clock: bool = True
    at_risk_pct: int = 75
    holidays: tuple = field(default_factory=tuple)


def business_hours(a: datetime, b: datetime, cal: Calendar, always: bool = False) -> float:
    if b <= a:
        return 0.0
    if always:
        return (b - a).total_seconds() / 3600
    total = 0.0
    d = a.date()
    while d <= b.date():
        if (d.weekday() < 5 or (d.weekday() == 5 and cal.saturday)) and d.isoformat() not in cal.holidays:
            s = max(a, datetime.combine(d, time(cal.start_hour)))
            e = min(b, datetime.combine(d, time(cal.end_hour)))
            if e > s:
                total += (e - s).total_seconds() / 3600
        d += timedelta(days=1)
    return total


def elapsed(start: datetime, end: datetime, pauses: list[tuple[datetime, datetime]], cal: Calendar, always: bool) -> float:
    h = business_hours(start, end, cal, always)
    if cal.pauses_stop_clock:
        for p0, p1 in pauses:
            s, e = max(p0, start), min(p1, end)
            if e > s:
                h -= business_hours(s, e, cal, always)
    return max(0.0, h)


def state(pct: float, cal: Calendar) -> tuple[str, str]:
    if pct >= 100:
        return "Breached", "L3 account manager" if pct >= 150 else "L2 service manager"
    if pct >= cal.at_risk_pct:
        return "At risk", "L1 team lead"
    return "On track", ""


def evaluate(ticket: dict, tier: str, events: list[dict], now: datetime, cal: Calendar) -> dict:
    ev = {}
    pauses, open_pause = [], None
    for e in sorted(events, key=lambda x: x["at"]):
        t = datetime.fromisoformat(e["at"])
        if e["event"] == "pause_start":
            open_pause = t
        elif e["event"] == "pause_end" and open_pause:
            pauses.append((open_pause, t)); open_pause = None
        else:
            ev[e["event"]] = t
    if open_pause:
        pauses.append((open_pause, now))
    created = ev["created"]
    always = cal.p1_24x7 and ticket["priority"] == "P1"
    f = TIER_FACTOR[tier]
    resp_t, res_t = TARGETS[ticket["priority"]][0] * f, TARGETS[ticket["priority"]][1] * f
    resp_h = elapsed(created, ev.get("responded", now), [], cal, always)
    res_h = elapsed(created, ev.get("resolved", now), pauses, cal, always)
    out = {"response_target_h": round(resp_t, 2), "resolution_target_h": round(res_t, 2), "response_h": round(resp_h, 2), "resolution_h": round(res_h, 2),
           "responded": "responded" in ev, "resolved": "resolved" in ev, "paused_h": round(sum((b - a).total_seconds() for a, b in pauses) / 3600, 1),
           "waiting": bool(open_pause)}
    out["response_met"] = resp_h <= resp_t
    out["resolution_met"] = res_h <= res_t
    pct = max(0.0 if out["responded"] else resp_h / resp_t * 100, res_h / res_t * 100)
    if out["resolved"]:
        out["sla_state"] = "Met" if out["response_met"] and out["resolution_met"] else "Missed"
        out["escalation"] = ""
    else:
        out["sla_state"], out["escalation"] = state(pct, cal)
    out["pct_used"] = round(pct, 1)
    out["remaining_h"] = round(res_t - res_h, 2)
    return out
