"""DataBridge engine: parse, detect headers, suggest mappings, convert types, validate. Pure functions."""
from __future__ import annotations

import csv
import difflib
import io
import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_COLS = 40

TARGETS: dict[str, dict] = {
    "work_orders": {
        "label": "Engineering work orders", "key": "work_order_id",
        "fields": [
            {"name": "work_order_id", "label": "Work order ID", "type": "text", "required": True, "synonyms": ["wo", "wo no", "wo number", "job id", "order id", "no wo"]},
            {"name": "customer_name", "label": "Customer", "type": "text", "required": True, "synonyms": ["client", "customer", "pelanggan", "account"]},
            {"name": "completion_date", "label": "Completion date", "type": "date", "required": True, "synonyms": ["completed", "date completed", "finish date", "tanggal selesai", "done date"]},
            {"name": "job_type", "label": "Job type", "type": "enum", "required": True,
             "choices": ["Corrective repair", "Electrical maintenance", "Scheduled inspection", "Controls & IT field service"], "synonyms": ["service type", "type", "jenis pekerjaan", "category"]},
            {"name": "labour_hours", "label": "Labour hours", "type": "decimal", "required": False, "min": 0, "max": 200, "synonyms": ["hours", "jam", "man hours", "labor hours"]},
            {"name": "amount_usd", "label": "Invoice amount (USD)", "type": "decimal", "required": True, "min": 0, "max": 1_000_000, "synonyms": ["amount", "value", "nilai", "total", "invoice amount"]},
        ],
    },
    "employees": {
        "label": "Employee master", "key": "employee_id",
        "fields": [
            {"name": "employee_id", "label": "Employee ID", "type": "text", "required": True, "synonyms": ["emp id", "nik", "employee no", "staff id", "id karyawan"]},
            {"name": "full_name", "label": "Full name", "type": "text", "required": True, "synonyms": ["name", "nama", "employee name", "nama lengkap"]},
            {"name": "department", "label": "Department", "type": "text", "required": True, "synonyms": ["dept", "departemen", "division", "unit"]},
            {"name": "join_date", "label": "Join date", "type": "date", "required": True, "synonyms": ["hire date", "start date", "tanggal masuk", "tmk", "joined"]},
            {"name": "employment_type", "label": "Employment type", "type": "enum", "required": True,
             "choices": ["Permanent", "Fixed Term", "Contract"], "synonyms": ["status", "contract type", "status karyawan", "type"]},
            {"name": "terminate_date", "label": "Termination date", "type": "date", "required": False, "synonyms": ["exit date", "end date", "tanggal keluar", "resign date"]},
        ],
    },
    "bank_lines": {
        "label": "Bank statement (receipts)", "key": "bank_line_id",
        "fields": [
            {"name": "bank_line_id", "label": "Transaction ID", "type": "text", "required": True, "synonyms": ["transaction id", "trx id", "no transaksi", "id transaksi", "bank ref", "transaction no"]},
            {"name": "statement_date", "label": "Value date", "type": "date", "required": True, "synonyms": ["date", "tanggal", "tgl", "value date", "posting date", "tanggal transaksi"]},
            {"name": "amount", "label": "Amount received (USD)", "type": "decimal", "required": True, "min": 0.01, "max": 1_000_000, "synonyms": ["credit", "kredit", "amount", "jumlah", "mutasi kredit", "nominal", "cr"]},
            {"name": "payer", "label": "Payer", "type": "text", "required": True, "synonyms": ["payer", "pengirim", "nama pengirim", "remitter", "from", "counterparty", "description name"]},
            {"name": "reference", "label": "Payment reference", "type": "text", "required": False, "synonyms": ["reference", "no ref", "keterangan", "berita", "remark", "memo", "narrative"]},
        ],
    },
}
ENUM_ALIASES = {"pkwtt": "Permanent", "tetap": "Permanent", "pkwt": "Fixed Term", "kontrak": "Contract", "fixed-term": "Fixed Term",
                "inspection": "Scheduled inspection", "repair": "Corrective repair", "electrical": "Electrical maintenance", "it": "Controls & IT field service"}


class ImportError_(ValueError):
    pass


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def parse_file(filename: str, raw: bytes) -> list[list[str]]:
    if len(raw) > MAX_BYTES:
        raise ImportError_("File is larger than 2 MB.")
    name = filename.lower()
    if name.endswith(".csv"):
        text = raw.decode("utf-8-sig", errors="strict") if _is_utf8(raw) else raw.decode("latin-1")
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t") if text.strip() else csv.excel
        rows = [list(r) for r in csv.reader(io.StringIO(text), dialect)]
    elif name.endswith(".xlsx"):
        if not raw.startswith(b"PK"):
            raise ImportError_("This is not a valid .xlsx file.")
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)  # cached values only; formulas never run
        ws = wb.worksheets[0]
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(["" if v is None else (v.isoformat() if isinstance(v, (datetime, date)) else str(v)) for v in r][:MAX_COLS])
            if len(rows) > MAX_ROWS + 20:
                break
        wb.close()
    else:
        raise ImportError_("Upload a .csv or .xlsx file.")
    rows = [[str(c).strip() for c in r[:MAX_COLS]] for r in rows]
    while rows and not any(rows[-1]):
        rows.pop()
    if not rows:
        raise ImportError_("The file is empty.")
    if len(rows) > MAX_ROWS + 20:
        raise ImportError_(f"The demo accepts up to {MAX_ROWS:,} rows.")
    return rows


def _is_utf8(raw: bytes) -> bool:
    try:
        raw.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def detect_header(rows: list[list[str]]) -> int:
    """First row in the top 10 where most cells are non-empty, non-numeric labels."""
    best, best_score = 0, -1.0
    for i, r in enumerate(rows[:10]):
        cells = [c for c in r if c]
        if not cells:
            continue
        labels = sum(1 for c in cells if not re.fullmatch(r"[-+]?[\d.,/ :]+", c))
        score = labels / max(len(r), 1) + (0.1 if len(cells) >= 3 else 0)
        if score > best_score + 0.05:
            best, best_score = i, score
    return best


def suggest_mapping(columns: list[str], target: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    used: set[str] = set()
    norm_cols = {c: _norm(c) for c in columns}
    for f in TARGETS[target]["fields"]:
        names = [_norm(f["name"]), _norm(f["label"])] + [_norm(s) for s in f["synonyms"]]
        best, score = None, 0.0
        for col, nc in norm_cols.items():
            if col in used:
                continue
            s = max(1.0 if nc == n else difflib.SequenceMatcher(None, nc, n).ratio() for n in names)
            if s > score:
                best, score = col, s
        out[f["name"]] = best if score >= 0.72 else None
        if out[f["name"]]:
            used.add(best)
    return out


def to_date(v: str) -> date:
    v = v.strip()
    if re.fullmatch(r"\d{5}(\.0)?", v):  # Excel serial
        return date(1899, 12, 30) + timedelta(days=int(float(v)))
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    raise ValueError("not a date (use YYYY-MM-DD or DD/MM/YYYY)")


def to_decimal(v: str) -> Decimal:
    s = re.sub(r"[^\d,.\-]", "", v.strip())
    if s.count(",") and s.count("."):
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif s.count(",") == 1 and len(s.split(",")[1]) != 3:
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError("not a number")


def convert(field: dict, raw: str):
    if raw.startswith("="):
        raise ValueError("looks like a spreadsheet formula; export values instead")
    t = field["type"]
    if t == "text":
        if len(raw) > 160:
            raise ValueError("longer than 160 characters")
        return raw
    if t == "date":
        return to_date(raw).isoformat()
    if t == "decimal":
        d = to_decimal(raw)
        if d < Decimal(str(field.get("min", "-1e18"))) or d > Decimal(str(field.get("max", "1e18"))):
            raise ValueError(f"outside {field.get('min')}–{field.get('max')}")
        return str(d.quantize(Decimal("0.01")))
    if t == "enum":
        m = {c.lower(): c for c in field["choices"]}
        key = raw.lower().strip()
        if key in m:
            return m[key]
        if key in ENUM_ALIASES and ENUM_ALIASES[key] in field["choices"]:
            return ENUM_ALIASES[key]
        raise ValueError("expected one of: " + ", ".join(field["choices"]))
    raise ValueError("unknown type")


def validate(rows: list[list[str]], header_row: int, columns: list[str], mapping: dict, target: str, existing_keys: set[str]) -> dict:
    spec = TARGETS[target]
    fields = {f["name"]: f for f in spec["fields"]}
    missing = [f["label"] for f in spec["fields"] if f["required"] and not mapping.get(f["name"])]
    if missing:
        raise ImportError_("Map these required fields first: " + ", ".join(missing))
    idx = {c: i for i, c in enumerate(columns)}
    for col in mapping.values():
        if col and col not in idx:
            raise ImportError_(f"Column '{col}' is not in the file.")
    seen: dict[str, int] = {}
    valid, errors = [], []
    data_rows = rows[header_row + 1:]
    blank = 0
    for n, r in enumerate(data_rows, start=header_row + 2):
        if not any(r):
            blank += 1
            continue
        rec, row_errs = {}, []
        for name, f in fields.items():
            col = mapping.get(name)
            raw = r[idx[col]].strip() if col and idx[col] < len(r) else ""
            if not raw:
                if f["required"]:
                    row_errs.append({"field": f["label"], "value": "", "message": "required"})
                rec[name] = None
                continue
            try:
                rec[name] = convert(f, raw)
            except ValueError as e:
                row_errs.append({"field": f["label"], "value": raw[:40], "message": str(e)})
        if target == "employees" and rec.get("terminate_date") and rec.get("join_date") and rec["terminate_date"] < rec["join_date"]:
            row_errs.append({"field": "Termination date", "value": rec["terminate_date"], "message": "before join date"})
        key = rec.get(spec["key"])
        if key:
            if key in seen:
                row_errs.append({"field": fields[spec["key"]]["label"], "value": key, "message": f"duplicate of row {seen[key]}"})
            elif key in existing_keys:
                row_errs.append({"field": fields[spec["key"]]["label"], "value": key, "message": "already imported earlier (would overwrite)"})
            seen.setdefault(key, n)
        if row_errs:
            errors.append({"row": n, "errors": row_errs})
        else:
            valid.append(rec)
    total = len(data_rows) - blank
    by_field: dict[str, int] = {}
    for e in errors:
        for x in e["errors"]:
            by_field[x["field"]] = by_field.get(x["field"], 0) + 1
    return {"total_rows": total, "valid_rows": len(valid), "invalid_rows": len(errors), "blank_rows_skipped": blank,
            "quality_score": round(len(valid) / total * 100, 1) if total else 0.0,
            "errors_by_field": dict(sorted(by_field.items(), key=lambda kv: -kv[1])),
            "errors": errors[:200], "preview": valid[:20], "valid": valid}
