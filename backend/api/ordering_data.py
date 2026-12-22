"""Example data for the distributor ordering demo: one market (Indonesia), one currency (IDR).

A fictional supplier, Nusa Pelita Wholesale, sells everyday goods by the case to six fictional distributors. Prices are
trade prices per unit in rupiah, set to sit below typical shelf prices for the same kind of product in Indonesia, so
the totals a buyer sees look like a real distributor's order. Nothing here is a real company, brand or price list.

Stock, order history and open orders are derived from the SKU with a stable hash, so every visit sees the same data.
"""
from __future__ import annotations

import zlib
from datetime import date, timedelta
from functools import lru_cache

MARKET, CURRENCY = "Indonesia", "IDR"
AS_OF = date(2026, 9, 30)
# Volume discount on the order value after it is checked, and its thresholds in rupiah.
DISCOUNTS = [(60_000_000, 0.03), (25_000_000, 0.015)]

CATEGORIES = ["Drinks", "Food", "Personal care", "Home care"]

# category, product type, brand, size, trade price per unit (IDR), units per case, variants
_LINES = [
    ("Drinks", "Mineral water", "Tirta Murni", "600 ml", 2_700, 24, ["Still"]),
    ("Drinks", "Mineral water", "Tirta Murni", "1.5 L", 4_900, 12, ["Still"]),
    ("Drinks", "Mineral water", "Tirta Murni", "19 L gallon refill", 17_500, 1, ["Still"]),
    ("Drinks", "Tea drink", "Kebun Teh", "350 ml", 3_600, 24, ["Jasmine", "Less sugar"]),
    ("Drinks", "Instant coffee", "Kopi Senja", "10 x 20 g", 13_800, 24, ["3-in-1", "Black"]),
    ("Drinks", "Tea bags", "Kebun Teh", "25 bags", 6_900, 48, ["Black", "Jasmine"]),
    ("Food", "Instant noodles", "Dapur Nusa", "85 g", 2_850, 40, ["Fried", "Chicken soup", "Curry"]),
    ("Food", "Sweet soy sauce", "Dapur Nusa", "520 ml", 19_400, 12, ["Original"]),
    ("Food", "Chili sauce", "Dapur Nusa", "335 ml", 11_900, 24, ["Hot", "Extra hot"]),
    ("Food", "Cooking oil", "Sawit Emas", "2 L pouch", 33_600, 6, ["Palm"]),
    ("Food", "Cooking oil", "Sawit Emas", "1 L bottle", 17_900, 12, ["Palm"]),
    ("Food", "Sweetened condensed milk", "Susu Lembah", "370 g", 12_300, 48, ["White", "Chocolate"]),
    ("Food", "Biscuits", "Renyah", "120 g", 8_700, 24, ["Butter", "Coconut"]),
    ("Food", "Wafer", "Renyah", "110 g", 7_400, 24, ["Chocolate", "Vanilla"]),
    ("Personal care", "Shampoo", "Segar Hari", "170 ml", 21_300, 24, ["Anti-dandruff", "Smooth"]),
    ("Personal care", "Body wash", "Segar Hari", "450 ml refill", 24_600, 12, ["Lime", "Milk"]),
    ("Personal care", "Bar soap", "Segar Hari", "4 x 85 g", 14_200, 36, ["Lime", "Rose"]),
    ("Personal care", "Toothpaste", "Gigi Kuat", "190 g", 13_600, 48, ["Fresh mint", "Kids strawberry"]),
    ("Personal care", "Deodorant roll-on", "Segar Hari", "50 ml", 18_700, 24, ["Fresh", "Sensitive"]),
    ("Personal care", "Sanitary pads", "Lembut", "20 pads", 16_300, 24, ["Day", "Night"]),
    ("Personal care", "Baby lotion", "Lembut", "100 ml", 19_600, 24, ["Mild"]),
    ("Home care", "Detergent powder", "Bersih Rumah", "800 g", 21_700, 12, ["Original", "Rose"]),
    ("Home care", "Liquid detergent", "Bersih Rumah", "750 ml refill", 18_300, 12, ["Original", "Sensitive"]),
    ("Home care", "Dishwashing liquid", "Bersih Rumah", "780 ml refill", 13_700, 12, ["Lime"]),
    ("Home care", "Fabric softener", "Bersih Rumah", "900 ml refill", 16_700, 12, ["Blue", "Pink"]),
    ("Home care", "Floor cleaner", "Bersih Rumah", "770 ml refill", 12_800, 12, ["Pine", "Lavender"]),
    ("Home care", "Toilet cleaner", "Kilat", "700 ml", 17_300, 12, ["Original"]),
    ("Home care", "Insect spray", "Kilat", "600 ml", 39_200, 12, ["Unscented"]),
    ("Home care", "Tissue box", "Lembut", "250 sheets", 14_700, 24, ["2-ply"]),
]

# Six distributors with different names, cities and credit, so the account picker never shows the same name twice.
ACCOUNTS = [
    {"code": "D-BDG-014", "name": "CV Sinar Abadi", "city": "Bandung", "province": "West Java", "credit_limit": 350_000_000, "lead_days": 2},
    {"code": "D-SBY-021", "name": "PT Maju Bersama Niaga", "city": "Surabaya", "province": "East Java", "credit_limit": 600_000_000, "lead_days": 3},
    {"code": "D-SMG-008", "name": "UD Karya Makmur", "city": "Semarang", "province": "Central Java", "credit_limit": 250_000_000, "lead_days": 3},
    {"code": "D-BKS-033", "name": "CV Mitra Sentosa", "city": "Bekasi", "province": "West Java", "credit_limit": 180_000_000, "lead_days": 1},
    {"code": "D-MDN-005", "name": "PT Lestari Jaya Distribusi", "city": "Medan", "province": "North Sumatra", "credit_limit": 450_000_000, "lead_days": 5},
    {"code": "D-MKS-012", "name": "UD Sumber Rezeki", "city": "Makassar", "province": "South Sulawesi", "credit_limit": 120_000_000, "lead_days": 6},
]
for _a in ACCOUNTS:
    _a["label"] = f"{_a['name']} · {_a['city']}"
    _a["region"] = _a["province"]


def _h(*parts) -> int:
    return zlib.crc32("|".join(str(p) for p in parts).encode())


@lru_cache(maxsize=1)
def products() -> dict[str, dict]:
    out, n = {}, 0
    for category, kind, brand, size, unit_price, case_size, variants in _LINES:
        for v in variants:
            n += 1
            sku = f"NP-{n:04d}"
            h = _h(sku, kind, v)
            # most lines are well stocked; about one in eight is low and one in fourteen is sold out
            cases = 0 if h % 14 == 0 else (2 + h % 5) if h % 8 == 0 else 40 + h % 260
            out[sku] = {
                "sku": sku, "name": f"{kind} {v} {size}", "type": kind, "variant": v, "brand": brand, "category": category,
                "size": size, "unit_price": unit_price, "case_size": case_size, "case_price": unit_price * case_size,
                "available_cases": cases, "available_units": cases * case_size,
                # the fields older callers used, kept with the same meaning
                "price": unit_price, "min_order": case_size, "pack": f"Case of {case_size}",
            }
    return out


def account(code: str) -> dict | None:
    return next((a for a in ACCOUNTS if a["code"] == code), None)


@lru_cache(maxsize=None)
def history(code: str) -> list[dict]:
    """Earlier orders of one distributor over the last 60 days, one line each, in whole cases. Newest first."""
    prods = list(products().values())
    rows = []
    for i in range(14):
        h = _h(code, i)
        p = prods[h % len(prods)]
        cases = 5 + h % 46
        day = AS_OF - timedelta(days=2 + (i * 4) + h % 3)
        age = (AS_OF - day).days
        status = "Submitted" if age <= 3 else "Confirmed" if age <= 6 else "In transit" if age <= 9 else "Delivered"
        rows.append({"order_id": f"SO-{code[2:5]}-{2600 + i:05d}", "distributor_code": code, "order_date": day.isoformat(),
                     "sku": p["sku"], "name": p["name"], "cases": cases, "quantity": cases * p["case_size"],
                     "value": cases * p["case_price"], "status": status})
    return sorted(rows, key=lambda r: r["order_date"], reverse=True)


def open_value(code: str) -> int:
    return sum(r["value"] for r in history(code) if r["status"] != "Delivered")


def discount_rate(subtotal: int) -> float:
    return next((rate for threshold, rate in DISCOUNTS if subtotal >= threshold), 0.0)
