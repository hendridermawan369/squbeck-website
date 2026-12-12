"""TimeOps: consolidate raw punches from different devices, apply shift rules, produce timecards, exceptions and payroll input.

Pure functions over plain dicts so the same engine can run on demo data or a client's database.
Rules (all editable in the demo):
- device users are mapped to employees (fingerprint PIN per device, face terminal by employee number); unknown users are exceptions;
- punches of one person closer than ``dedupe_seconds`` are one punch; the device's in/out key is ignored (often wrong) and the
  first punch of a shift is the clock-in, the last the clock-out;
- a punch belongs to the roster day whose shift window (start − 4 h … end + 6 h) contains it; night shifts end the next morning;
- late = clock-in after start + grace; early leave = clock-out before end − grace;
- overtime = minutes after shift end, ignored below ``ot_min_minutes``, rounded down to ``ot_rounding``; with
  ``require_ot_approval`` only hours covered by an approved request are paid, the rest is an exception;
- work on a rest day is rest-day overtime (same approval rule); office shifts deduct an unpaid break.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

SHIFTS = {"M": ("Morning", time(7), time(15)), "A": ("Afternoon", time(15), time(23)), "N": ("Night", time(23), time(7)),
          "O": ("Office", time(8), time(17))}


@dataclass(frozen=True)
class Rules:
    grace_minutes: int = 5
    early_grace_minutes: int = 5
    dedupe_seconds: int = 120
    ot_min_minutes: int = 30
    ot_rounding: int = 15
    require_ot_approval: bool = True
    office_break_minutes: int = 60


@dataclass
class Correction:
    employee_id: str
    work_date: str
    kind: str  # set_in, set_out, excuse_late, approve_ot, mark_leave
    value: str | float | None = None


@dataclass
class Day:
    employee_id: str
    work_date: date
    shift: str
    punches: list[datetime] = field(default_factory=list)


def shift_bounds(d: date, code: str) -> tuple[datetime, datetime]:
    _, st, en = SHIFTS[code]
    start = datetime.combine(d, st)
    end = datetime.combine(d + timedelta(days=1) if code == "N" else d, en)
    return start, end


def floor_to(minutes: float, step: int) -> int:
    step = max(1, step)
    return int(minutes // step * step)


def compute(staff: list[dict], roster: list[dict], raw: list[dict], ot_requests: list[dict], rules: Rules,
            corrections: list[Correction] = ()) -> dict:
    by_pin = {(s["device_id"], s["device_pin"]): s["employee_id"] for s in staff}
    by_id = {s["employee_id"]: s for s in staff}
    exceptions: list[dict] = []

    # 1. map device users and collect punches per employee
    per_emp: dict[str, list[datetime]] = defaultdict(list)
    unmapped = Counter()
    for p in raw:
        emp = p["device_user"] if p["device_type"] == "face" else by_pin.get((p["device_id"], str(p["device_user"])))
        if emp not in by_id:
            unmapped[(p["device_id"], p["device_user"])] += 1
            continue
        per_emp[emp].append(datetime.fromisoformat(p["punched_at"]))
    for (dev, user), n in unmapped.items():
        exceptions.append({"type": "Unmapped device user", "employee_id": None, "full_name": f"{dev} user {user}", "work_date": None,
                           "detail": f"{n} punch(es) from a device user with no employee link", "severity": "High"})

    # 2. de-duplicate
    removed = 0
    for emp, ps in per_emp.items():
        ps.sort()
        kept = []
        for t in ps:
            if kept and (t - kept[-1]).total_seconds() < rules.dedupe_seconds:
                removed += 1
                continue
            kept.append(t)
        per_emp[emp] = kept

    # 3. roster days and assignment of punches to the day whose window contains them
    days: dict[tuple[str, date], Day] = {}
    for r in roster:
        d = date.fromisoformat(r["work_date"])
        days[(r["employee_id"], d)] = Day(r["employee_id"], d, r["shift_code"])
    corr = defaultdict(list)
    for c in corrections:
        corr[(c.employee_id, c.work_date)].append(c)
    for emp, ps in per_emp.items():
        for t in ps:
            placed = False
            for d in (t.date(), t.date() - timedelta(days=1), t.date() + timedelta(days=1)):
                day = days.get((emp, d))
                if day and day.shift in SHIFTS:
                    s, e = shift_bounds(d, day.shift)
                    if s - timedelta(hours=4) <= t <= e + timedelta(hours=6):
                        day.punches.append(t); placed = True
                        break
            if not placed:
                d = t.date() if t.hour >= 5 else t.date() - timedelta(days=1)
                day = days.get((emp, d))
                if day is None:
                    day = days[(emp, d)] = Day(emp, d, "OFF")
                day.punches.append(t)

    # 4. approved OT per day
    approved = defaultdict(float)
    for o in ot_requests:
        if o["status"] == "Approved":
            approved[(o["employee_id"], o["work_date"])] += float(o["hours_approved"])

    cards: list[dict] = []
    totals: dict[str, Counter] = defaultdict(Counter)
    for (emp, d), day in sorted(days.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        key = (emp, d.isoformat())
        cs = corr.get(key, [])
        shift = "LV" if any(c.kind == "mark_leave" for c in cs) else day.shift
        ps = sorted(day.punches)
        t_in = ps[0] if ps else None
        t_out = ps[-1] if len(ps) > 1 else None
        if len(ps) == 1 and shift in SHIFTS:  # one punch: decide whether it is the in or the out
            s, e = shift_bounds(d, shift)
            if abs((ps[0] - e).total_seconds()) < abs((ps[0] - s).total_seconds()):
                t_in, t_out = None, ps[0]
        for c in cs:
            if c.kind in ("set_in", "set_out") and c.value:
                hh, mm = map(int, str(c.value).split(":"))
                base = d
                if c.kind == "set_out" and shift == "N":
                    base = d + timedelta(days=1)
                t = datetime.combine(base, time(hh, mm))
                if c.kind == "set_in":
                    t_in = t
                else:
                    t_out = t
        approved_h = approved.get(key, 0.0) + sum(float(c.value or 0) for c in cs if c.kind == "approve_ot")
        card = {"employee_id": emp, "full_name": by_id[emp]["full_name"], "department": by_id[emp]["department"], "site": by_id[emp]["location"],
                "work_date": d.isoformat(), "shift": shift, "shift_name": SHIFTS[shift][0] if shift in SHIFTS else {"OFF": "Rest day", "LV": "Leave"}.get(shift, shift),
                "clock_in": t_in.isoformat(timespec="minutes") if t_in else None, "clock_out": t_out.isoformat(timespec="minutes") if t_out else None,
                "punches": len(ps), "worked_hours": 0.0, "late_minutes": 0, "early_minutes": 0, "ot_hours": 0.0, "rest_day_hours": 0.0,
                "ot_unapproved_hours": 0.0, "status": "", "flags": []}
        tot = totals[emp]
        if shift == "LV":
            card["status"] = "Leave"; tot["leave_days"] += 1
        elif shift in SHIFTS:
            tot["scheduled_days"] += 1
            s, e = shift_bounds(d, shift)
            if not t_in and not t_out:
                card["status"] = "Absent"; tot["absent_days"] += 1
                exceptions.append(_exc("Absent without record", card, "Scheduled shift with no punches and no approved leave", "High"))
            else:
                tot["present_days"] += 1
                if not t_in or not t_out:
                    card["status"] = "Missing punch"; tot["missing_punches"] += 1
                    which = "clock-in" if not t_in else "clock-out"
                    card["flags"].append(f"Missing {which}")
                    exceptions.append(_exc("Missing punch", card, f"No {which}; enter the time from the supervisor's sheet", "Medium"))
                else:
                    card["status"] = "Complete"
                    brk = rules.office_break_minutes if shift == "O" else 0
                    card["worked_hours"] = round(max(0.0, ((t_out - t_in).total_seconds() / 60 - brk) / 60), 2)
                    tot["worked_hours"] += card["worked_hours"]
                late = (t_in - s).total_seconds() / 60 if t_in else 0
                if t_in and late > rules.grace_minutes and not any(c.kind == "excuse_late" for c in cs):
                    card["late_minutes"] = int(late); tot["late_count"] += 1; tot["late_minutes"] += int(late)
                    card["flags"].append(f"Late {int(late)} min")
                    if late > 30:
                        exceptions.append(_exc("Late arrival", card, f"Clocked in {int(late)} min after shift start", "Low"))
                early = (e - t_out).total_seconds() / 60 if t_out else 0
                if t_out and early > rules.early_grace_minutes:
                    card["early_minutes"] = int(early); tot["early_count"] += 1
                    card["flags"].append(f"Left {int(early)} min early")
                    exceptions.append(_exc("Early leave", card, f"Clocked out {int(early)} min before shift end", "Low"))
                if t_out and t_in:
                    extra = (t_out - e).total_seconds() / 60
                    ot_min = floor_to(extra, rules.ot_rounding) if extra >= rules.ot_min_minutes else 0
                    _apply_ot(card, tot, ot_min / 60, approved_h, rules, exceptions, "ot_hours", "Overtime")
        else:  # rest day
            if t_in and t_out:
                mins = (t_out - t_in).total_seconds() / 60
                hours = floor_to(mins, rules.ot_rounding) / 60 if mins >= rules.ot_min_minutes else 0
                card["status"] = "Rest-day work"
                _apply_ot(card, tot, hours, approved_h, rules, exceptions, "rest_day_hours", "Rest-day work")
            elif ps:
                card["status"] = "Missing punch"; card["flags"].append("Single punch on a rest day")
                exceptions.append(_exc("Missing punch", card, "One punch on a rest day; confirm whether the person worked", "Medium"))
            else:
                card["status"] = "Rest day"
        cards.append(card)

    employees = []
    for s in staff:
        t = totals[s["employee_id"]]
        employees.append({"employee_id": s["employee_id"], "full_name": s["full_name"], "department": s["department"], "site": s["location"],
                          "roster_group": s["roster_group"], "scheduled_days": t["scheduled_days"], "present_days": t["present_days"],
                          "leave_days": t["leave_days"], "absent_days": t["absent_days"], "late_count": t["late_count"], "late_minutes": t["late_minutes"],
                          "early_count": t["early_count"], "missing_punches": t["missing_punches"], "worked_hours": round(t["worked_hours"], 2),
                          "ot_hours": round(t["ot_hours"], 2), "rest_day_hours": round(t["rest_day_hours"], 2), "ot_unapproved_hours": round(t["ot_unapproved_hours"], 2)})
    return {"cards": cards, "employees": employees, "exceptions": exceptions, "duplicates_removed": removed,
            "unmapped_punches": sum(unmapped.values()), "raw_punches": len(raw)}


def _exc(kind, card, detail, severity):
    return {"type": kind, "employee_id": card["employee_id"], "full_name": card["full_name"], "department": card["department"],
            "site": card["site"], "work_date": card["work_date"], "shift": card["shift_name"], "clock_in": card["clock_in"],
            "clock_out": card["clock_out"], "detail": detail, "severity": severity}


def _apply_ot(card, tot, hours, approved_h, rules, exceptions, field_, label):
    if hours <= 0:
        return
    paid = min(hours, approved_h) if rules.require_ot_approval else hours
    card[field_] = round(paid, 2)
    tot[field_] += paid
    unapproved = round(hours - paid, 2)
    if unapproved > 0:
        card["ot_unapproved_hours"] = unapproved
        tot["ot_unapproved_hours"] += unapproved
        card["flags"].append(f"{unapproved:g} h without approval")
        exceptions.append(_exc("Overtime without approval", card, f"{label}: {hours:g} h worked, {approved_h:g} h approved", "Medium"))
