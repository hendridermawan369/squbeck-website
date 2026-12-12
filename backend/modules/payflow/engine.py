"""PayFlow: payroll calculation from a pay master, attendance and overtime (TimeOps) and loans.

Pure functions. The policy is configuration, not law: overtime multipliers, social-security percentage and the
withholding table are illustrative defaults that a client replaces with its own validated rules.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date

PERIOD = ("2026-09-01", "2026-09-30")


@dataclass(frozen=True)
class Policy:
    proration: str = "calendar"            # calendar days or working days (Mon–Fri) employed in the period
    ot_divisor: int = 173                  # monthly base / divisor = hourly rate
    ot_first_hour: float = 1.5             # weekday: first overtime hour
    ot_next_hours: float = 2.0             # weekday: following hours
    ot_rest_day: float = 2.0               # rest-day hours
    social_pct: float = 3.0                # employee social-security contribution (illustrative)
    employer_social_pct: float = 6.24      # employer cost (illustrative)
    tax_free: float = 450.0                # illustrative monthly withholding table
    tax_low_rate: float = 5.0
    tax_low_band: float = 600.0
    tax_high_rate: float = 15.0
    variance_pct: float = 10.0             # flag net pay changes larger than this vs last month
    max_loan_pct: float = 30.0             # flag loan installments above this share of gross


@dataclass
class Line:
    employee_id: str
    full_name: str
    department: str
    site: str
    grade: str
    days_factor: float = 1.0
    base: float = 0.0
    transport: float = 0.0
    shift: float = 0.0
    meal: float = 0.0
    overtime: float = 0.0
    gross: float = 0.0
    social: float = 0.0
    tax: float = 0.0
    loan: float = 0.0
    net: float = 0.0
    previous_net: float | None = None
    bank_name: str | None = None
    bank_account: str | None = None
    ot_hours: float = 0.0
    present_days: int = 0
    held: bool = False
    checks: list = field(default_factory=list)


def _days(start: date, end: date, mode: str) -> int:
    n = (end - start).days + 1
    if mode == "calendar":
        return n
    return sum(1 for i in range(n) if date.fromordinal(start.toordinal() + i).weekday() < 5)


def proration(m: dict, mode: str) -> float:
    p0, p1 = date.fromisoformat(PERIOD[0]), date.fromisoformat(PERIOD[1])
    a = date.fromisoformat(m["join_date_in_period"]) if m.get("join_date_in_period") else p0
    b = date.fromisoformat(m["exit_date_in_period"]) if m.get("exit_date_in_period") else p1
    return round(_days(a, b, mode) / _days(p0, p1, mode), 4)


def tax_for(taxable: float, p: Policy) -> float:
    if taxable <= p.tax_free:
        return 0.0
    low = min(taxable - p.tax_free, p.tax_low_band)
    high = max(0.0, taxable - p.tax_free - p.tax_low_band)
    return round(low * p.tax_low_rate / 100 + high * p.tax_high_rate / 100, 2)


def compute(master: list[dict], previous: dict[str, float], cards: list[dict], p: Policy, holds: set[str] = frozenset()) -> dict:
    """cards: TimeOps daily timecards (paid weekday overtime per day in ot_hours, rest-day hours in rest_day_hours)."""
    by_emp = defaultdict(list)
    for c in cards:
        by_emp[c["employee_id"]].append(c)
    lines = []
    for m in master:
        f = proration(m, p.proration)
        hourly = m["base_monthly"] / p.ot_divisor
        days = by_emp.get(m["employee_id"], [])
        ot_pay = 0.0
        ot_h = 0.0
        for c in days:
            h = c["ot_hours"]
            if h > 0:
                ot_pay += hourly * (min(1.0, h) * p.ot_first_hour + max(0.0, h - 1.0) * p.ot_next_hours)
            if c["rest_day_hours"] > 0:
                ot_pay += hourly * c["rest_day_hours"] * p.ot_rest_day
            ot_h += h + c["rest_day_hours"]
        present = sum(1 for c in days if c["status"] in ("Complete", "Missing punch", "Rest-day work"))
        ln = Line(m["employee_id"], m["full_name"], m["department"], m["site"], m["grade"], days_factor=f,
                  base=round(m["base_monthly"] * f, 2), transport=round(m["transport_allowance"] * f, 2), shift=round(m["shift_allowance"] * f, 2),
                  meal=round(m["meal_per_day"] * present, 2), overtime=round(ot_pay, 2), bank_name=m["bank_name"], bank_account=m["bank_account"],
                  ot_hours=round(ot_h, 2), present_days=present, previous_net=previous.get(m["employee_id"]))
        ln.gross = round(ln.base + ln.transport + ln.shift + ln.meal + ln.overtime, 2)
        ln.social = round(ln.gross * p.social_pct / 100, 2)
        ln.tax = tax_for(ln.gross - ln.social, p)
        ln.loan = round(min(m["loan_installment"], m["loan_outstanding"]) if m["loan_outstanding"] else m["loan_installment"], 2)
        ln.net = round(ln.gross - ln.social - ln.tax - ln.loan, 2)
        ln.held = m["employee_id"] in holds
        if f < 1:
            ln.checks.append(("info", "Prorated: " + (f"joined {m['join_date_in_period']}" if m.get("join_date_in_period") else f"left {m['exit_date_in_period']}")))
        if not ln.bank_account:
            ln.checks.append(("block" if not ln.held else "info", "No bank account on file" + (" — payment held" if ln.held else "")))
        if ln.net <= 0:
            ln.checks.append(("block", "Net pay is zero or negative"))
        if ln.loan and ln.gross and ln.loan / ln.gross * 100 > p.max_loan_pct:
            ln.checks.append(("warn", f"Loan installment is {ln.loan / ln.gross * 100:.0f}% of gross"))
        if ln.previous_net and abs(ln.net - ln.previous_net) / ln.previous_net * 100 > p.variance_pct and f == 1:
            ln.checks.append(("warn", f"Net pay {'up' if ln.net > ln.previous_net else 'down'} {abs(ln.net - ln.previous_net) / ln.previous_net * 100:.0f}% vs August"))
        lines.append(ln)
    out = [asdict(x) for x in lines]
    blocking = sum(1 for x in lines for c in x.checks if c[0] == "block")
    payable = [x for x in lines if not x.held and x.bank_account]
    totals = {k: round(sum(getattr(x, k) for x in lines), 2) for k in ("base", "transport", "shift", "meal", "overtime", "gross", "social", "tax", "loan", "net")}
    totals.update(employees=len(lines), bank_total=round(sum(x.net for x in payable), 2), held_total=round(sum(x.net for x in lines if x.held), 2),
                  employer_social=round(totals["gross"] * p.employer_social_pct / 100, 2))
    fp = hashlib.sha256(json.dumps({"policy": asdict(p), "holds": sorted(holds), "lines": [(x.employee_id, x.net, x.gross) for x in lines]},
                                   sort_keys=True).encode()).hexdigest()
    return {"lines": out, "totals": totals, "blocking": blocking, "fingerprint": fp}
