"""Building AC Monitoring prototype: one floor of cassette AC units, one day of EXAMPLE readings.

Nothing here is connected to a building, a controller, a meter, a gateway or a PLC. The readings are generated below,
the same on every visit, so the rules can be tried and tested. Every alert carries the reading and the rule that raised
it. Where the pattern has several usual causes the alert lists them as possibilities with the check to do; it never
names a failed part as a fact. A unit whose readings are too sparse is shown as "insufficient data" instead of being
judged. Inspection records are checked here and kept only in the visitor's browser tab.
"""
from __future__ import annotations

import math
import statistics
import zlib
from datetime import date
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/api/v1/demos/ac", tags=["demos"])

BUILDING, FLOOR = "Example office building", "Floor 7"
DAY = date(2026, 9, 30)
STEP_MIN = 5                         # one reading every five minutes
POINTS = 24 * 60 // STEP_MIN         # 288 a day
NOW = 15 * 60 // STEP_MIN            # "now" is 15:00 on the example day
HOURS = (8, 18)                      # agreed running hours
DEFAULT_TARIFF = 1_450               # example rupiah per kWh; the visitor can change it

# cooling capacity (kW) -> electrical input at full load (kW), roughly a cooling efficiency of 3.2
INPUT_KW = {3.5: 1.10, 5.3: 1.65, 7.1: 2.20}

UNITS = [
    ("AC-701", "Open office north", 7.1, True), ("AC-702", "Open office north", 7.1, True),
    ("AC-703", "Meeting room 2", 3.5, True), ("AC-704", "Meeting room 1", 3.5, True),
    ("AC-705", "Reception", 5.3, True), ("AC-706", "Open office south", 7.1, True),
    ("AC-707", "Pantry", 5.3, True), ("AC-708", "Open office south", 7.1, True),
    ("AC-709", "Meeting room 3", 3.5, True), ("AC-710", "Finance room", 5.3, True),
    ("AC-711", "Manager room", 3.5, True), ("AC-712", "Print and storage", 5.3, False),
]

RULES = [
    {"id": "R1", "name": "Running outside agreed hours", "rule": "Runs 30 minutes or more outside 08:00-18:00 on the day."},
    {"id": "R2", "name": "Draws more power than similar units", "rule": "Average power while running is more than 1.3 times the median of units with the same capacity that have full readings."},
    {"id": "R3", "name": "Starts and stops too often", "rule": "Starts more than 4 times in one clock hour."},
    {"id": "R4", "name": "Small temperature drop across the unit", "rule": "Return air minus supply air averages under 6 °C over at least 60 running minutes."},
    {"id": "R5", "name": "Not enough readings", "rule": "More than 2 hours of readings missing on the day: the unit is not judged by R2 or R4."},
]
RULE = {r["id"]: r for r in RULES}

# What a technician would usually suspect for each pattern, and what to check. Shown as possibilities, never as a finding.
GUIDE = {
    "R1": (["Timer or schedule not set on the controller", "Left on by hand after a meeting or overnight"],
           "Check the unit's timer and schedule, and ask who uses the room after hours."),
    "R2": (["Dirty filter or coil", "Low refrigerant charge", "Fan running slow", "Room load higher than the unit was sized for"],
           "Inspect and clean the filter and coil, check fan speed, then measure refrigerant pressures if use stays high."),
    "R3": (["Thermostat sensor sitting in the cold airflow", "Unit too large for the room", "A protection trip that resets itself"],
           "Check where the thermostat senses, the setpoint and any error codes on the controller."),
    "R4": (["Dirty filter or coil", "Low refrigerant charge", "Supply air sensor out of place"],
           "Measure return and supply air with a handheld thermometer, inspect the filter and coil, and check refrigerant pressures."),
}


def _h(*parts) -> float:
    return (zlib.crc32("|".join(map(str, parts)).encode()) % 10_000) / 10_000


def _in_hours(i: int) -> bool:
    return HOURS[0] * 60 <= i * STEP_MIN < HOURS[1] * 60


@lru_cache(maxsize=None)
def readings(unit: str) -> list[dict]:
    """One day of example readings for one unit: kW drawn and, where a sensor is fitted, return and supply air °C.
    A missing reading is None. The patterns that the rules should find are written in here on purpose."""
    _, zone, cap, temp = next(u for u in UNITS if u[0] == unit)
    rated = INPUT_KW[cap]
    out = []
    for i in range(POINTS):
        t = i * STEP_MIN
        hour = t / 60
        on = _in_hours(i)
        if unit == "AC-703" and (hour >= 18 or 6 <= hour < 8):       # left running after hours and started early
            on = True
        load = 0.55 + 0.25 * math.sin(math.pi * (hour - 8) / 10) + 0.06 * (_h(unit, i) - 0.5)
        kw = rated * max(0.35, min(0.95, load)) if on else 0.004
        if unit == "AC-708" and on:                                   # draws more than its neighbours
            kw *= 1.42
        if unit == "AC-711" and on and 13 <= hour < 16:                # on, off, on, off every five minutes
            on = (i % 2 == 0)
            kw = rated * 0.9 if on else 0.004
        ret = sup = None
        if temp:
            ret = round(25.4 + 1.2 * math.sin(math.pi * (hour - 6) / 14) + 0.4 * (_h(unit, "r", i) - 0.5), 1)
            split = 4.8 if unit == "AC-708" else 10.5
            sup = round(ret - split + 0.6 * (_h(unit, "s", i) - 0.5), 1) if on else round(ret - 0.8, 1)
        row = {"t": f"{t // 60:02d}:{t % 60:02d}", "kw": round(kw, 3), "running": on, "return_c": ret, "supply_c": sup}
        if unit == "AC-705" and 10 <= hour < 14:                       # controller stopped reporting for four hours
            row = {"t": row["t"], "kw": None, "running": None, "return_c": None, "supply_c": None}
        out.append(row)
    return out


def _fmt_minutes(m: int) -> str:
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


@lru_cache(maxsize=1)
def _analysis() -> dict[str, dict]:
    res = {}
    for unit, zone, cap, temp in UNITS:
        r = readings(unit)
        present = [x for x in r if x["kw"] is not None]
        missing_min = (POINTS - len(present)) * STEP_MIN
        kwh = sum(x["kw"] for x in present) * STEP_MIN / 60
        run_min = sum(STEP_MIN for x in present if x["running"])
        outside = [i for i, x in enumerate(r) if x["running"] and not _in_hours(i)]
        starts_by_hour = {}
        for i in range(1, POINTS):
            if r[i]["running"] and r[i - 1]["running"] is False:
                starts_by_hour[i * STEP_MIN // 60] = starts_by_hour.get(i * STEP_MIN // 60, 0) + 1
        splits = [x["return_c"] - x["supply_c"] for x in present if x["running"] and x["return_c"] is not None and x["supply_c"] is not None]
        run_kw = [x["kw"] for x in present if x["running"]]
        res[unit] = {"unit": unit, "zone": zone, "capacity_kw": cap, "has_temp": temp, "kwh": round(kwh, 1), "run_min": run_min,
                     "avg_kw": round(sum(run_kw) / len(run_kw), 2) if run_kw else 0,
                     "missing_min": missing_min, "outside": outside, "starts_by_hour": starts_by_hour, "splits": splits,
                     "coverage": round(len(present) / POINTS * 100)}
    return res


def _alerts(a: dict, all_: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    alerts, insufficient = [], []
    judged = a["missing_min"] <= 120

    def add(rid: str, reading: str):
        causes, check = GUIDE[rid]
        alerts.append({"rule_id": rid, "rule_name": RULE[rid]["name"], "rule": RULE[rid]["rule"], "reading": reading,
                       "possible_causes": causes, "check": check, "confirmed": False})

    if not judged:
        insufficient.append({"rule_id": "R5", "rule": RULE["R5"]["rule"],
                             "reading": f"{_fmt_minutes(a['missing_min'])} of readings missing ({a['coverage']}% of the day received)."})
    if a["outside"]:
        mins = len(a["outside"]) * STEP_MIN
        if mins >= 30:
            first = a["outside"][0] * STEP_MIN
            add("R1", f"Ran {_fmt_minutes(mins)} outside 08:00-18:00, first from {first // 60:02d}:{first % 60:02d}.")
    if judged:
        peers = [x["avg_kw"] for k, x in all_.items() if x["capacity_kw"] == a["capacity_kw"] and k != a["unit"] and x["missing_min"] <= 120]
        if len(peers) >= 2:
            med = statistics.median(peers)
            if a["avg_kw"] > 1.3 * med:
                add("R2", f"Drew {a['avg_kw']:.2f} kW on average while running, against a median of {med:.2f} kW for {len(peers)} other "
                          f"{a['capacity_kw']} kW units (+{(a['avg_kw'] / med - 1) * 100:.0f}%).")
        else:
            insufficient.append({"rule_id": "R2", "rule": RULE["R2"]["rule"], "reading": "Fewer than two comparable units with full readings."})
    if a["starts_by_hour"]:
        hour, n = max(a["starts_by_hour"].items(), key=lambda kv: kv[1])
        if n > 4:
            add("R3", f"Started {n} times between {hour:02d}:00 and {hour + 1:02d}:00.")
    if not a["has_temp"]:
        insufficient.append({"rule_id": "R4", "rule": RULE["R4"]["rule"], "reading": "No return or supply air sensor is fitted on this unit."})
    elif judged and len(a["splits"]) * STEP_MIN >= 60:
        avg = sum(a["splits"]) / len(a["splits"])
        if avg < 6:
            add("R4", f"Return minus supply air averaged {avg:.1f} °C over {_fmt_minutes(len(a['splits']) * STEP_MIN)} of running.")
    return alerts, insufficient


def data_gap(insufficient: list[dict]) -> str | None:
    """The one definition of "Not enough data", used by the tile, the filter and the unit badge:
    a unit has a gap when at least one check could not run. The label says which kind of gap."""
    if not insufficient:
        return None
    return "Missing readings" if any(x["rule_id"] == "R5" for x in insufficient) else "Check not run"



# A small building-maintenance case queue built from the same observations as the unit view.
# The review order is an example workflow choice, not a diagnosis or a calculated risk score.
CASE_ORDER = (
    ("AC-708", "Review first", "Two different checks need the same unit inspected.", "Compare airflow and filter/coil condition, then verify sensor placement and refrigerant pressures if needed."),
    ("AC-711", "Review", "Repeated starts call for a control and protection check.", "Check thermostat position, setpoint and controller error history."),
    ("AC-703", "Confirm schedule", "The unit ran beyond the agreed building hours.", "Ask the floor team about room use and verify the controller timer."),
    ("AC-705", "Restore readings", "Four hours of readings are absent; energy and cost are partial.", "Check the controller, gateway and meter feed before judging performance."),
    ("AC-712", "Check sensor availability", "The return/supply temperature check cannot run.", "Confirm whether the controller exposes both air temperatures or if sensors are needed."),
)


def case_queue(units: list[dict]) -> list[dict]:
    """Engineer review cards; all observations are derived from the current example floor response."""
    by_id = {u["unit"]: u for u in units}
    cases = []
    for unit_id, review, why, next_check in CASE_ORDER:
        u = by_id[unit_id]
        observations = [
            {"rule_id": a["rule_id"], "name": a["rule_name"], "reading": a["reading"]}
            for a in u["alerts"]
        ] + [
            {"rule_id": gap["rule_id"], "name": "Check unavailable", "reading": gap["reading"]}
            for gap in u["insufficient"] if unit_id in ("AC-705", "AC-712")
        ]
        cases.append({
            "id": f"BM-F7-{unit_id}", "unit": unit_id, "zone": u["zone"],
            "review": review, "why": why, "observations": observations,
            "next_check": next_check, "coverage_pct": u["coverage_pct"],
            "state": "Awaiting engineer review", "confirmed_fault": False,
        })
    return cases


def floor_view(tariff: int) -> dict:
    all_ = _analysis()
    units = []
    for unit, *_ in UNITS:
        a = all_[unit]
        alerts, insufficient = _alerts(a, all_)
        now = readings(unit)[NOW]
        state = "No reading" if now["kw"] is None else "Running" if now["running"] else "Off"
        units.append({"unit": unit, "zone": a["zone"], "capacity_kw": a["capacity_kw"], "has_temp": a["has_temp"], "state_now": state,
                      "kwh": a["kwh"], "cost": round(a["kwh"] * tariff), "run_hours": round(a["run_min"] / 60, 1),
                      "coverage_pct": a["coverage"], "kwh_is_partial": a["missing_min"] > 0, "alerts": alerts, "insufficient": insufficient,
                      "data_gap": data_gap(insufficient)})
    total_kwh = round(sum(u["kwh"] for u in units), 1)
    return {"building": BUILDING, "floor": FLOOR, "day": DAY.isoformat(), "now": readings(UNITS[0][0])[NOW]["t"],
            "hours": f"{HOURS[0]:02d}:00-{HOURS[1]:02d}:00", "tariff": tariff, "currency": "IDR",
            "disclosure": "Example readings for one day. This prototype is not connected to any building, controller, meter, gateway or PLC.",
            "totals": {"units": len(units), "running_now": sum(u["state_now"] == "Running" for u in units), "kwh": total_kwh,
                       "cost": round(total_kwh * tariff), "alerts": sum(len(u["alerts"]) for u in units),
                       "insufficient": sum(u["data_gap"] is not None for u in units),
                       # kWh and cost add up the readings received; units with missing intervals make them partial
                       "kwh_is_partial": any(u["kwh_is_partial"] for u in units),
                       "partial_units": [u["unit"] for u in units if u["kwh_is_partial"]],
                       "missing_minutes": sum(all_[u["unit"]]["missing_min"] for u in units)},
            "rules": RULES, "units": units, "cases": case_queue(units)}


@router.get("/floor")
def floor(tariff: int = Query(DEFAULT_TARIFF, ge=100, le=10_000)):
    return floor_view(tariff)


@router.get("/units/{unit}/readings")
def unit_readings(unit: str):
    if unit not in {u[0] for u in UNITS}:
        raise HTTPException(404, "Unknown unit.")
    return {"unit": unit, "step_min": STEP_MIN, "hours": f"{HOURS[0]:02d}:00-{HOURS[1]:02d}:00", "items": readings(unit)}


class InspectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit: str
    rule_id: Literal["R1", "R2", "R3", "R4", "R5"]
    technician: str = Field(min_length=2, max_length=60)
    checked: str = Field(min_length=5, max_length=500)
    found: str = Field(min_length=3, max_length=500)
    outcome: Literal["Fixed", "No fault found", "Needs a part or a specialist", "Watch for another week"]


@router.post("/inspections")
def inspection(body: InspectionIn):
    """Checks an inspection record and returns it; the browser keeps it. Nothing is stored on the server."""
    if body.unit not in {u[0] for u in UNITS}:
        raise HTTPException(404, "Unknown unit.")
    return {**body.model_dump(), "rule_name": RULE[body.rule_id]["name"], "recorded_for": DAY.isoformat(),
            "note": "Kept in this browser tab only. The finding is what the technician recorded, not a diagnosis by the system."}
