"""Render a frozen ReportPilot snapshot to PDF (ReportLab) or Excel (openpyxl)."""
from __future__ import annotations

import io
from datetime import datetime

from .compute import fmt

INK, FOREST, LIME, GREY = "#0F1E17", "#2F6B45", "#C6F165", "#4B5A52"


def _label(period: str) -> str:
    return datetime.strptime(period, "%Y-%m").strftime("%B %Y")


def _change(k) -> str:
    return "n/a" if k.get("change_pct") is None else f"{k['change_pct']:+.1f}%"


def to_pdf(run) -> bytes:
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    s = run.snapshot
    ink, forest, lime, grey = (colors.HexColor(c) for c in (INK, FOREST, LIME, GREY))
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=15, textColor=ink)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=12, textColor=grey)
    h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=24, leading=28, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=14, spaceAfter=6, textColor=forest)
    status = "APPROVED" if run.status == "Approved" else "DRAFT — not approved"
    approved = f"Approved by {run.reviewer} on {run.approved_at:%d %b %Y %H:%M} UTC" if run.status == "Approved" else "Awaiting approval by the report owner"

    def table(data, widths, num_cols=()):
        t = Table(data, colWidths=widths, repeatRows=1)
        st = [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
              ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2FAE1")), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
              ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#DEDDD4")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]
        st += [("ALIGN", (c, 0), (c, -1), "RIGHT") for c in num_cols]
        t.setStyle(TableStyle(st))
        return t

    story = [Spacer(1, 30 * mm), Paragraph("SQUBECK · ReportPilot", small), Spacer(1, 4), Paragraph(s["title"], h1),
             Paragraph(f"Reporting period: <b>{_label(s['period'])}</b> (data to {s['as_of']})", body),
             Paragraph(f"Report #{run.id} · version {run.version} · <b>{status}</b>", body), Paragraph(approved, small), Spacer(1, 10 * mm),
             Paragraph("Synthetic demo data. Calculated in Python from a frozen snapshot; reprinting this report reproduces the same figures.", small),
             PageBreak(), Paragraph("1. Executive summary", h2), Paragraph(run.narrative, body),
             Paragraph("2. Key performance indicators", h2)]
    rows = [["Metric", _label(s["period"]), "Previous month", "Change"]] + \
           [[k["label"], fmt(k["value"], k["unit"]), fmt(k["previous"], k["unit"]), _change(k)] for k in s["kpis"]]
    story.append(table(rows, [80 * mm, 32 * mm, 32 * mm, 24 * mm], (1, 2, 3)))

    story.append(Paragraph("3. Six-month trend", h2))
    keys = [k for k in s["trend"][0] if k != "period"]
    chart_key = keys[0]
    d = Drawing(170 * mm, 62 * mm)
    bc = VerticalBarChart()
    bc.x, bc.y, bc.width, bc.height = 14 * mm, 10 * mm, 150 * mm, 46 * mm
    bc.data = [[t[chart_key] or 0 for t in s["trend"]]]
    bc.categoryAxis.categoryNames = [_label(t["period"])[:3] + " " + t["period"][2:4] for t in s["trend"]]
    bc.bars[0].fillColor, bc.bars[0].strokeColor = colors.HexColor("#A9DD4F"), None
    bc.valueAxis.valueMin = 0
    bc.valueAxis.labels.fontSize = bc.categoryAxis.labels.fontSize = 7
    bc.valueAxis.labels.fontName = bc.categoryAxis.labels.fontName = bc.barLabels.fontName = "Helvetica"
    bc.valueAxis.labelTextFormat = lambda v: f"{v:,.0f}"
    bc.barLabelFormat, bc.barLabels.fontSize, bc.barLabels.nudge = (lambda v: f"{v:,.0f}"), 6.5, 6
    d.add(bc)
    d.add(String(14 * mm, 58 * mm, chart_key.replace("_", " ").capitalize(), fontSize=8, fontName="Helvetica", fillColor=grey))
    story.append(d)
    trows = [["Month"] + [k.replace("_", " ").capitalize() for k in keys]] + \
            [[_label(t["period"])] + [("n/a" if t[k] is None else f"{t[k]:,.0f}") for k in keys] for t in s["trend"]]
    story.append(table(trows, [40 * mm] + [128 * mm / len(keys)] * len(keys), tuple(range(1, len(keys) + 1))))

    story.append(Paragraph(f"4. {s['breakdown']['label']}", h2))
    story.append(table([["Category", "Value"]] + [[r["label"], f"{r['value']:,.0f}"] for r in s["breakdown"]["rows"]], [120 * mm, 48 * mm], (1,)))
    story.append(Paragraph(f"5. {s['detail']['label']}", h2))
    det = [s["detail"]["columns"]] + [[f"{c:,.2f}" if isinstance(c, float) else str(c) for c in r] for r in s["detail"]["rows"]]
    n = len(s["detail"]["columns"])
    story.append(table(det, [168 * mm / n] * n, (n - 1,)) if len(det) > 1 else Paragraph("None at month end.", body))
    story.append(Paragraph("6. Methodology and definitions", h2))
    for term, text in s["definitions"]:
        story.append(Paragraph(f"<b>{term}.</b> {text}", body))

    buf = io.BytesIO()

    def deco(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(grey)
        canvas.drawString(18 * mm, 10 * mm, f"SQUBECK ReportPilot · {s['title']} · {_label(s['period'])}")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        if run.status != "Approved":
            canvas.setFont("Helvetica-Bold", 64)
            canvas.setFillColor(colors.HexColor("#E9E8E1"))
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "DRAFT")
        canvas.restoreState()

    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                      title=s["title"], author="SQUBECK ReportPilot").build(story, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()


def to_xlsx(run) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    s = run.snapshot
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="0F1E17"), PatternFill("solid", fgColor="F2FAE1")
    fmt_for = {"usd": '"USD" #,##0', "count": "#,##0", "days": "0.0", "pct": "0.0", "years": "0.0"}

    def sheet(ws, header, rows, widths, numfmts=None):
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill, c.alignment = head_font, head_fill, Alignment(vertical="center")
        for r in rows:
            ws.append(r)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col, nf in (numfmts or {}).items():
            for cell in ws[col][1:]:
                cell.number_format = nf

    ws = wb.active
    ws.title = "Summary"
    sheet(ws, ["Metric", "Unit", s["period"], "Previous month", "Change %"],
          [[k["label"], k["unit"], k["value"], k["previous"], k.get("change_pct")] for k in s["kpis"]], [46, 10, 16, 16, 12])
    for row in ws.iter_rows(min_row=2):
        nf = fmt_for.get(row[1].value, "#,##0.00")
        row[2].number_format = row[3].number_format = nf
        row[4].number_format = "0.0"
    meta = wb.create_sheet("Report")
    for r in [("Title", s["title"]), ("Period", s["period"]), ("Data to", s["as_of"]), ("Report id", run.id), ("Version", run.version),
              ("Status", run.status), ("Approved by", run.reviewer or ""), ("Approved at (UTC)", run.approved_at.strftime("%Y-%m-%d %H:%M") if run.approved_at else ""),
              ("Summary", run.narrative), ("Data", "Synthetic demo data")]:
        meta.append(list(r))
    meta.column_dimensions["A"].width, meta.column_dimensions["B"].width = 20, 110
    for c in meta["B"]:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    keys = [k for k in s["trend"][0] if k != "period"]
    sheet(wb.create_sheet("Trend"), ["Month"] + keys, [[t["period"]] + [t[k] for k in keys] for t in s["trend"]], [12] + [16] * len(keys))
    sheet(wb.create_sheet("Breakdown"), ["Category", "Value"], [[r["label"], r["value"]] for r in s["breakdown"]["rows"]], [36, 16], {"B": "#,##0"})
    sheet(wb.create_sheet("Detail"), s["detail"]["columns"], s["detail"]["rows"], [18] * len(s["detail"]["columns"]))
    sheet(wb.create_sheet("Definitions"), ["Term", "Definition"], [list(x) for x in s["definitions"]], [34, 100])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
