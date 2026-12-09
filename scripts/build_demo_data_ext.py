"""Extended synthetic datasets (run after build_demo_data.py):
HRIS modules (attendance, overtime, leave requests, 5-year leave history, payroll, claims, loans, performance,
training, recruitment, career), an events/training calendar, and a B2B ordering catalogue.

    python scripts/build_demo_data_ext.py <folder-with-*_DEMO_SQUBECK.xlsx>

IDs and categories come from the workbooks; amounts, dates and statuses are re-derived with seeded rules
(see BUSINESS_RULES.md §8) because the workbook values are uniform placeholders.
"""
from __future__ import annotations

import sqlite3
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_demo_data import AS_OF, OUT_DB, find, read, rng_for, weighted  # noqa: E402

REGION = {"Jakarta HQ": "DKI Jakarta", "Bandung Office": "West Java", "Surabaya Branch": "East Java", "Medan Site": "North Sumatra", "Remote Hub": "Remote"}
GRADE_BASE = {f"G{i}": b for i, b in enumerate([520, 610, 720, 860, 1040, 1280, 1600, 2050, 2700, 3600], start=1)}


def months_back(n):
    out, y, m = [], AS_OF.year, AS_OF.month
    for _ in range(n):
        out.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return list(reversed(out))


def month_end(y, m):
    return (date(y + (m // 12), m % 12 + 1, 1) - timedelta(days=1))


def active(e, d):
    return date.fromisoformat(e["join_date"]) <= d and (not e["terminate_date"] or date.fromisoformat(e["terminate_date"]) > d)


def main(folder: Path):
    con = sqlite3.connect(OUT_DB)
    _df = pd.read_sql("select * from hr_employees", con)
    emps = _df.astype(object).where(_df.notna(), None).to_dict("records")
    hris = find(folder, "HRIS")
    tr_titles = sorted(read(hris, "Training_Records").training_title.unique())
    providers = sorted(read(hris, "Training_Records").provider_name.unique())
    vac_titles = sorted(read(hris, "Vacancies").job_title.unique())
    T = {k: [] for k in ["att", "ot", "lr", "lh", "pay", "cl", "ln", "pf", "trn", "car"]}
    months12 = months_back(12)
    for e in emps:
        g = rng_for("hrx" + e["employee_id"])
        eid, join = e["employee_id"], date.fromisoformat(e["join_date"])
        base = GRADE_BASE.get(e["grade"], 900) * float(g.uniform(0.9, 1.12))
        ops = e["group_name"] in ("Operations",)
        for (y, m) in months12:
            end = month_end(y, m)
            if not active(e, end):
                continue
            sched = 22 if not ops else 24
            leave = int(g.choice([0, 0, 0, 1, 1, 2, 3]))
            absent = int(g.random() < 0.06)
            late = int(g.poisson(0.8))
            ot = round(float(max(0, g.normal(9 if ops else 3, 4))), 1)
            T["att"].append([eid, f"{y:04d}-{m:02d}", sched, sched - leave - absent, leave, absent, late, ot, int(g.random() < 0.12)])
            if ot > 4:
                n = int(g.integers(1, 4))
                for k in range(n):
                    T["ot"].append([f"OT-{eid[4:]}-{y % 100:02d}{m:02d}{k}", eid, date(y, m, int(g.integers(1, 28))).isoformat(),
                                    "Rest day" if g.random() < 0.25 else "Workday", round(ot / n, 1),
                                    "Approved" if end < AS_OF - timedelta(days=20) or g.random() < 0.7 else str(g.choice(["Pending", "Rejected"]))])
            if leave and g.random() < 0.8:
                s = date(y, m, int(g.integers(1, 25)))
                T["lr"].append([f"LR-{eid[4:]}-{y % 100:02d}{m:02d}", eid, str(g.choice(["Annual leave", "Annual leave", "Sick leave", "Marriage leave", "Compassionate leave"])),
                                (s - timedelta(days=int(g.integers(3, 20)))).isoformat(), s.isoformat(), (s + timedelta(days=leave - 1)).isoformat(), leave,
                                "Approved" if end < AS_OF else str(g.choice(["Approved", "Waiting supervisor", "Waiting manager"]))])
        # 5-year annual leave history (Indonesian practice: 12 days after 12 months' service; carry-forward capped at 6 days)
        carry = 0.0
        for yr in range(AS_OF.year - 4, AS_OF.year + 1):
            if join > date(yr, 12, 31) or (e["terminate_date"] and date.fromisoformat(e["terminate_date"]) < date(yr, 1, 1)):
                continue
            ent = 0.0 if (date(yr, 12, 31) - join).days < 365 else (15.0 if (date(yr, 1, 1) - join).days > 365 * 8 else 12.0)
            if ent == 0 and (date(yr, 12, 31) - join).days > 120 and g.random() < 0.04:
                ent = 12.0  # granted before 12 months of service: a data error the audit must catch
            if yr == AS_OF.year:
                ent = round(ent * AS_OF.month / 12, 1)
            used = float(min(ent + carry, max(0, round(g.normal((ent + carry) * 0.7, 3)))))
            if g.random() < 0.02:
                used = ent + carry + float(g.integers(1, 4))  # data error the audit must catch
            expired = max(0.0, carry - used) if yr < AS_OF.year else 0.0
            closing = round(ent + carry - used - expired, 1)
            T["lh"].append([eid, yr, ent, carry, used, expired, closing])
            carry = float(min(6.0, max(0.0, closing))) if yr < AS_OF.year else 0.0
            if yr < AS_OF.year and closing > 6 and g.random() < 0.08:
                carry = float(closing)  # cap not applied: a data error the audit must catch
        # payroll: last 6 months
        for (y, m) in months12[-6:]:
            end = month_end(y, m)
            if not active(e, end):
                continue
            allow = round(base * float(g.uniform(0.12, 0.25)), 2)
            otp = round(base / 173 * 1.5 * float(g.uniform(0, 10 if ops else 3)), 2)
            gross = round(base + allow + otp, 2)
            ded = round(gross * float(g.uniform(0.07, 0.12)), 2)
            T["pay"].append([f"{y:04d}-{m:02d}", eid, round(base, 2), allow, otp, gross, ded, round(gross - ded, 2),
                             "Paid" if end < AS_OF else ("Exception" if g.random() < 0.02 else "Ready for approval")])
        if g.random() < 0.55:
            for k in range(int(g.integers(1, 3))):
                d = AS_OF - timedelta(days=int(g.integers(1, 330)))
                cat = str(g.choice(["Outpatient", "Dental", "Optical", "Outpatient"]))
                amt = round(float(g.lognormal(3.6 if cat != "Optical" else 4.4, 0.5)), 2)
                st = "Paid" if d < AS_OF - timedelta(days=30) else str(g.choice(["Submitted", "Verified", "Needs receipt"]))
                T["cl"].append([f"CL-{eid[4:]}{k}", eid, cat, d.isoformat(), amt, amt if st in ("Paid", "Verified") else 0.0, st])
        if g.random() < 0.12:
            p = round(float(g.choice([300, 500, 800, 1200, 2000])), 2)
            n = int(g.choice([6, 10, 12, 24]))
            start = AS_OF - timedelta(days=int(g.integers(30, 700)))
            paid_m = min(n, (AS_OF - start).days // 30)
            T["ln"].append([f"LN-{eid[4:]}", eid, str(g.choice(["Employee advance", "Housing support", "Transport"])), start.isoformat(), p, n,
                            round(p / n, 2), round(p - p / n * paid_m, 2), "Settled" if paid_m >= n else "Active"])
        if active(e, AS_OF) and (AS_OF - join).days > 180:
            r = int(np.clip(round(g.normal(3.2, 0.8)), 1, 5))
            T["pf"].append([eid, "2026", str(g.choice(["Delivery", "Quality", "Learning", "Customer"])), int(np.clip(r + g.integers(0, 2), 1, 5)), r,
                            str(g.choice(["Calibrated", "Calibrated", "Pending committee"]))])
        for k in range(int(g.poisson(1.2))):
            d = AS_OF - timedelta(days=int(g.integers(-40, 360)))
            if d < join:
                continue
            ttype = str(g.choice(["Classroom", "E-Learning", "Workshop"]))
            hrs = {"Classroom": 16, "E-Learning": 4, "Workshop": 8}[ttype]
            st = "Registered" if d > AS_OF else ("Completed" if g.random() < 0.9 else "No show")
            T["trn"].append([f"TR-{eid[4:]}{k}", eid, str(g.choice(tr_titles)), str(g.choice(providers)), ttype, d.isoformat(), hrs,
                             round(hrs * float(g.uniform(9, 22)), 2), st, int(g.integers(65, 99)) if st == "Completed" else None])
        if g.random() < 0.08 and (AS_OF - join).days > 365:
            d = AS_OF - timedelta(days=int(g.integers(1, 360)))
            T["car"].append([f"CE-{eid[4:]}", eid, str(g.choice(["Promotion", "Transfer", "Role change", "Acting assignment"])), d.isoformat(), e["grade"], e["department"]])
    cols = {
        "att": ["employee_id", "period", "scheduled_days", "present_days", "leave_days", "absent_days", "late_count", "overtime_hours", "missing_punches"],
        "ot": ["claim_id", "employee_id", "work_date", "day_type", "hours", "status"],
        "lr": ["request_id", "employee_id", "leave_type", "submitted_date", "start_date", "end_date", "days", "status"],
        "lh": ["employee_id", "year", "entitlement", "carried_in", "used", "expired", "closing"],
        "pay": ["period", "employee_id", "base_pay", "allowances", "overtime_pay", "gross_pay", "deductions", "net_pay", "status"],
        "cl": ["claim_id", "employee_id", "category", "claim_date", "amount", "approved_amount", "status"],
        "ln": ["loan_id", "employee_id", "loan_type", "start_date", "principal", "installments", "monthly_deduction", "outstanding", "status"],
        "pf": ["employee_id", "cycle", "goal_type", "self_rating", "manager_rating", "calibration_status"],
        "trn": ["training_id", "employee_id", "title", "provider", "training_type", "start_date", "hours", "cost", "status", "score"],
        "car": ["event_id", "employee_id", "event_type", "effective_date", "grade", "department"],
    }
    names = {"att": "hr_attendance", "ot": "hr_overtime", "lr": "hr_leave_requests", "lh": "hr_leave_history", "pay": "hr_payroll", "cl": "hr_claims",
             "ln": "hr_loans", "pf": "hr_performance", "trn": "hr_training", "car": "hr_career"}
    for k, rows in T.items():
        pd.DataFrame(rows, columns=cols[k]).to_sql(names[k], con, index=False, if_exists="replace")
        print(f"  {names[k]}: {len(rows):,}")
    con.execute("CREATE INDEX IF NOT EXISTS ix_att_period ON hr_attendance(period)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_pay_period ON hr_payroll(period)")
    # region on employees
    con.execute("ALTER TABLE hr_employees ADD COLUMN region TEXT") if "region" not in [r[1] for r in con.execute("PRAGMA table_info(hr_employees)")] else None
    for loc, reg in REGION.items():
        con.execute("UPDATE hr_employees SET region=? WHERE location=?", (reg, loc))

    # vacancies with a realistic funnel
    g = rng_for("vacancies")
    depts = sorted({e["department"] for e in emps})
    vac = []
    for i in range(60):
        opened = AS_OF - timedelta(days=int(g.integers(5, 160)))
        applicants = int(g.integers(8, 120))
        screened = int(applicants * g.uniform(0.3, 0.6)); interviewed = int(screened * g.uniform(0.3, 0.6)); offered = int(min(interviewed, g.integers(0, 4)))
        hired = int(min(offered, g.integers(0, 3)))
        status = "Filled" if hired else ("Offer" if offered else ("Interviewing" if interviewed else "Open"))
        vac.append([f"VAC-{i + 1:03d}", str(g.choice(vac_titles)), str(g.choice(depts)), weighted(g, [(k, 1) for k in REGION]), int(g.integers(1, 4)),
                    opened.isoformat(), status, str(g.choice(["High", "Standard", "Standard"])), applicants, screened, interviewed, offered, hired, (AS_OF - opened).days])
    pd.DataFrame(vac, columns=["vacancy_id", "job_title", "department", "location", "openings", "opened_date", "status", "priority", "applicants",
                               "screened", "interviewed", "offered", "hired", "days_open"]).to_sql("hr_vacancies", con, index=False, if_exists="replace")

    # events / training sessions calendar: one row per scheduled session; venues set capacity, kinds set duration
    g = rng_for("events")
    rooms = {"Jakarta HQ · Auditorium": 250, "Jakarta HQ · Room 3A": 30, "Surabaya Branch · Training room": 40, "Bandung Office · Hall": 120, "Medan Office · Meeting room 2": 24}
    online = "Online · Video call"
    sessions = []  # (title, kind, start, hours, venue, capacity)
    day0 = datetime.combine(AS_OF, time())
    used = set()
    def slot(offset, hour, venue):
        while (offset, venue) in used:
            offset += 1
        while (day0 + timedelta(days=offset)).weekday() >= 5:
            offset += 1
        used.add((offset, venue))
        return day0 + timedelta(days=offset, hours=hour)
    courses = list(dict.fromkeys(tr_titles))
    for i in range(36):
        t = courses[i % len(courses)]
        kind = ["Classroom", "Workshop", "Webinar"][int(g.choice([0, 0, 1, 2]))]
        venue = online if kind == "Webinar" else str(g.choice([r for r in rooms if "Auditorium" not in r]))
        hours = {"Webinar": float(g.choice([1, 1.5, 2])), "Workshop": float(g.choice([3, 4])), "Classroom": float(g.choice([4, 8]))}[kind]
        hour = 9 if hours == 8 else int(g.choice([9, 10, 13, 14]))
        cap = int(g.choice([100, 150, 300])) if kind == "Webinar" else rooms[venue]
        sessions.append((t, kind, slot(int(g.integers(-45, 76)), hour, venue), hours, venue, cap))
    for m in (-30, 0, 30, 60):  # monthly new joiner orientation, first working days of each month
        first = (AS_OF.replace(day=1) + timedelta(days=m + 3)).replace(day=2)
        sessions.append(("New joiner orientation", "Classroom", slot((first - AS_OF).days, 9, "Jakarta HQ · Room 3A"), 4.0, "Jakarta HQ · Room 3A", 30))
    for d_ in (-20, 10, 40):
        sessions.append(("Payroll cut-off briefing for HR admins", "Webinar", slot(d_, 10, online), 1.0, online, 120))
    sessions.append(("Town hall: Q3 business review", "Town hall", slot(-25, 15, "Jakarta HQ · Auditorium"), 1.5, "Jakarta HQ · Auditorium", 250))
    sessions.append(("Town hall: Q4 business update", "Town hall", slot(35, 15, "Jakarta HQ · Auditorium"), 1.5, "Jakarta HQ · Auditorium", 250))
    sessions.append(("Safety stand-down: Plant Operations", "Briefing", slot(-8, 8, "Bandung Office · Hall"), 1.0, "Bandung Office · Hall", 120))
    sessions.append(("Safety stand-down: Warehouses", "Briefing", slot(21, 8, "Surabaya Branch · Training room"), 1.0, "Surabaya Branch · Training room", 40))
    sessions.append(("Year-end awards evening", "Celebration", slot(73, 18, "Jakarta HQ · Auditorium"), 4.0, "Jakarta HQ · Auditorium", 250))
    sessions.sort(key=lambda x: x[2])
    ev = []
    for i, (t, kind, start, hours, venue, cap) in enumerate(sessions):
        far = (start.date() - AS_OF).days
        fill = g.uniform(0.55, 1.08) if far < 0 else g.uniform(0.15, 0.6) + max(0, 0.45 - far / 120) + (0.3 if g.random() < 0.1 else 0)
        reg = int(min(cap, cap * fill))
        ev.append([f"EV-{i + 1:03d}", t, kind, start.isoformat(timespec="minutes"), hours, venue, cap, reg,
                   int(reg * g.uniform(0.72, 0.96)) if start.date() < AS_OF else 0, str(g.choice(depts)), str(g.choice(providers))])
    pd.DataFrame(ev, columns=["event_id", "title", "kind", "starts_at", "duration_h", "venue", "capacity", "registered", "checked_in", "host_department",
                              "facilitator"]).to_sql("ev_events", con, index=False, if_exists="replace")

    # B2B ordering catalogue from FMCG SKUs, with realistic product names
    fm = find(folder, "FMCG")
    pm = read(fm, "PRODUCT_MASTER")
    fg = read(fm, "FINISHED_GOODS_BALANCES").groupby("product_sku").available_units.sum()
    dist = read(fm, "DISTRIBUTORS")
    catalog_names = {
        "Household": [("Liquid detergent", ["Original", "Lavender", "Colour care", "Sensitive"], ["800 ml", "1.6 L"]), ("Detergent powder", ["Original", "Fresh"], ["900 g", "1.8 kg"]),
                      ("Dishwashing liquid", ["Lime", "Original", "Green tea"], ["750 ml", "400 ml"]), ("Floor cleaner", ["Pine", "Lavender", "Lemon"], ["800 ml", "1.6 L"]),
                      ("Fabric softener", ["Floral", "Blue", "Sensitive"], ["900 ml", "1.8 L"]), ("Glass cleaner", ["Original"], ["500 ml"]), ("Bathroom cleaner", ["Original", "Fresh"], ["750 ml"]),
                      ("Toilet cleaner", ["Original", "Ocean"], ["500 ml"]), ("Insect spray", ["Odourless", "Citrus"], ["600 ml"]), ("Air freshener", ["Jasmine", "Citrus", "Ocean"], ["300 ml"]),
                      ("Garbage bags", ["Medium", "Large"], ["20 pcs", "50 pcs"]), ("Tissue box", ["2-ply"], ["250 sheets"])],
        "Personal Care": [("Body wash", ["Original", "Milk", "Sakura", "Sport"], ["450 ml", "250 ml"]), ("Shampoo", ["Anti-dandruff", "Smooth", "Herbal", "Kids"], ["340 ml", "170 ml"]),
                          ("Toothpaste", ["Whitening", "Herbal", "Sensitive", "Kids"], ["190 g", "120 g"]), ("Hand soap", ["Antibacterial", "Aloe"], ["250 ml", "400 ml refill"]),
                          ("Deodorant roll-on", ["Men", "Women", "Sensitive"], ["50 ml"]), ("Face wash", ["Acne care", "Brightening", "Oil control"], ["100 ml"]),
                          ("Bar soap", ["Original", "Lime", "Charcoal"], ["110 g", "4 x 85 g"]), ("Conditioner", ["Smooth", "Repair"], ["320 ml"]),
                          ("Baby lotion", ["Mild"], ["200 ml"]), ("Hair oil", ["Coconut", "Aloe"], ["150 ml"]), ("Sanitary pads", ["Day", "Night"], ["10 pcs", "20 pcs"])],
        "Packaged Goods": [("Instant noodles", ["Chicken curry", "Fried", "Chicken soup", "Spicy"], ["85 g", "5 x 85 g"]), ("Rice crackers", ["Original", "Seaweed", "Cheese"], ["120 g"]),
                           ("Instant coffee", ["3-in-1", "Black", "Latte"], ["10 x 20 g", "200 g"]), ("Tea bags", ["Jasmine", "Black", "Green"], ["25 pcs", "50 pcs"]),
                           ("Cooking oil", ["Palm"], ["1 L", "2 L"]), ("Sweet soy sauce", ["Original"], ["520 ml", "220 ml refill"]), ("Chili sauce", ["Original", "Extra hot"], ["340 ml"]),
                           ("Sweetened condensed milk", ["White", "Chocolate"], ["370 g"]), ("Wafer", ["Chocolate", "Vanilla"], ["130 g"]), ("Biscuits", ["Butter", "Coconut"], ["200 g"]),
                           ("Mineral water", ["Still"], ["600 ml", "1.5 L"]), ("Canned sardines", ["Tomato sauce", "Chili"], ["155 g"])],
    }
    pools = {}
    for cat, items in catalog_names.items():
        combos = [(b, v, sz) for b, vs, szs in items for v in vs for sz in szs]
        rng_for("names" + cat).shuffle(combos)
        pools[cat] = combos
    taken = {k: 0 for k in pools}
    rows = []
    for i, r in enumerate(pm.itertuples(index=False)):
        g = rng_for("sku" + r.product_sku)
        pool = pools[r.product_category]
        base, variant, size = pool[taken[r.product_category] % len(pool)]
        rnd = taken[r.product_category] // len(pool)
        taken[r.product_category] += 1
        pack = r.pack_size
        unit = round(float(g.uniform(0.6, 6.5)), 2)
        mult = {"Single": 1, "Pack of 6": 6, "Case of 12": 12}.get(pack, 1)
        brand = r.brand_name.replace("Demo ", "Nusa ").replace("Sample ", "Pelita ").replace("Example ", "Rumah ")
        name = f"{base} {variant} {size}" + (["", " value pack", " promo pack", " bundle"][rnd % 4])
        rows.append([r.product_sku, name, brand, r.product_category, pack, round(unit * mult * 0.92, 2), int(fg.get(r.product_sku, 0)),
                     int(mult * g.choice([1, 2, 4])) if mult > 1 else int(g.choice([6, 12, 24]))])
    pd.DataFrame(rows, columns=["sku", "name", "brand", "category", "pack", "price", "available_units", "min_order"]).to_sql("ec_products", con, index=False, if_exists="replace")
    d = dist[["distributor_code", "distributor_name", "region", "credit_limit_sample_usd", "service_level_days"]].copy()
    d["distributor_name"] = [f"{n} Distribution" for n in ["Sinar", "Maju", "Karya", "Mitra", "Sentosa", "Abadi", "Jaya", "Makmur", "Utama", "Lestari"] * 10][:len(d)]
    d["distributor_name"] = [f"{n} {d.region.iloc[i]}" for i, n in enumerate(d.distributor_name)]
    d.columns = ["code", "name", "region", "credit_limit", "lead_days"]
    d.to_sql("ec_distributors", con, index=False, if_exists="replace")
    do = read(fm, "DISTRIBUTOR_ORDERS")
    price = {r[0]: r[5] for r in rows}
    hist = []
    for r in do.head(3000).itertuples(index=False):
        g = rng_for("do" + r.distributor_order_id)
        od = AS_OF - timedelta(days=int(g.integers(1, 200)))
        qty = int(g.integers(2, 40))
        st = "Delivered" if od < AS_OF - timedelta(days=10) else str(g.choice(["Confirmed", "Picking", "Shipped"]))
        hist.append([r.distributor_order_id, r.distributor_code, od.isoformat(), r.product_sku, qty, round(qty * price.get(r.product_sku, 5), 2), st])
    pd.DataFrame(hist, columns=["order_id", "distributor_code", "order_date", "sku", "quantity", "value", "status"]).to_sql("ec_orders", con, index=False, if_exists="replace")
    con.commit(); con.execute("VACUUM"); con.close()
    print(f"done: {OUT_DB.stat().st_size // 1024} KB")




def tidy_names():
    """Workbook full names sometimes repeat the surname ("Amira Pranata Pranata"); keep one."""
    con = sqlite3.connect(OUT_DB)
    for eid, name in con.execute("SELECT employee_id, full_name FROM hr_employees").fetchall():
        parts = name.split()
        if len(parts) >= 3 and parts[-1] == parts[-2]:
            con.execute("UPDATE hr_employees SET full_name=? WHERE employee_id=?", (" ".join(parts[:-1]), eid))
    con.commit(); con.close()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
    tidy_names()
