"""One-page findings brief for a plant manager: KPI strip, the three largest opportunities, evidence, $ and action."""

from __future__ import annotations

import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from plant_analyst import analysis as A
from plant_analyst.models import Dataset

NAVY = colors.HexColor("#1F3A5F")
INK = colors.HexColor("#16212B")
INK2 = colors.HexColor("#5B6770")
GRID = colors.HexColor("#E3E8EC")
STATUS = {"Green": colors.HexColor("#D5EFDF"), "Amber": colors.HexColor("#FBEBCB"), "Red": colors.HexColor("#F8D7D7")}

H1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=NAVY)
SUB = ParagraphStyle("sub", fontName="Helvetica", fontSize=8.5, leading=11, textColor=INK2)
H2 = ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=INK)
BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=8.3, leading=10.4, textColor=INK)
SMALL = ParagraphStyle("small", fontName="Helvetica", fontSize=7, leading=8.6, textColor=INK2)
VAL = ParagraphStyle("val", fontName="Helvetica-Bold", fontSize=15, leading=17, textColor=NAVY, alignment=2)
CELL = ParagraphStyle("cell", fontName="Helvetica", fontSize=7.6, leading=9, textColor=INK, alignment=1)
CELLB = ParagraphStyle("cellb", parent=CELL, fontName="Helvetica-Bold")


def _kpi_table(t: Dataset) -> Table:
    kp = A.plant_kpis(t)
    fmt = {"Tonnes per run hour": "{:.0f}", "Uptime": "{:.1f}%", "Fuel per tonne": "{:.2f}", "Cost per tonne": "${:.2f}",
           "QC pass rate": "{:.0f}%", "Truck wait at load-out": "{:.0f} min"}
    head = [Paragraph("Plant", CELLB), Paragraph("Tonnes", CELLB)] + [
        Paragraph(f"{k}<br/><font size=6 color='#5B6770'>{A.KPI_UNITS[k]}</font>", CELLB) for k in fmt]
    rows, style = [head], [
        ("GRID", (0, 0), (-1, -1), 0.4, GRID), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F7F9FA")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    for i, r in kp.iterrows():
        row = [Paragraph(f"<b>{r['plant']}</b>", CELL), Paragraph(f"{r['Tonnes'] / 1000:,.0f}k", CELL)]
        for j, (k, f) in enumerate(fmt.items(), start=2):
            tg = r[f"{k} target"]
            tgs = "" if tg is None or tg != tg else f"<br/><font size=6 color='#5B6770'>target {f.format(tg)}</font>"
            row.append(Paragraph(f.format(r[k]) + tgs, CELL))
            if r[f"{k} status"] in STATUS:
                style.append(("BACKGROUND", (j, i + 1), (j, i + 1), STATUS[r[f"{k} status"]]))
        rows.append(row)
    tb = Table(rows, colWidths=[1.05 * inch, 0.6 * inch] + [0.92 * inch] * 6)
    tb.setStyle(TableStyle(style))
    return tb


def _finding_block(i: int, f: A.Finding) -> KeepTogether:
    ev_style = ParagraphStyle("ev", parent=BODY, leftIndent=9, bulletIndent=1, spaceAfter=1)
    left = [
        Paragraph(f"{i}. {f.title}", H2),
        Paragraph(f"<font color='#5B6770'>{f.plant} · owner: {f.owner}</font>", SMALL),
        Spacer(1, 3),
        Paragraph("<b>Evidence</b>", BODY),
        *[Paragraph(e, ev_style, bulletText="\u2022") for e in f.evidence],
        Spacer(1, 2),
        Paragraph(f"<b>Recommended action.</b> {f.action}", BODY),
    ]
    right = [Paragraph(A.fmt_money(f.value_cad), VAL), Paragraph("per season", ParagraphStyle("ps", parent=SMALL, alignment=2)),
             Spacer(1, 4), Paragraph(f"<i>How valued:</i> {f.basis}", ParagraphStyle("hv", parent=SMALL, alignment=0))]
    tb = Table([[left, right]], colWidths=[5.45 * inch, 1.65 * inch])
    tb.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOX", (0, 0), (-1, -1), 0.6, GRID),
        ("LINEBEFORE", (0, 0), (0, 0), 3, NAVY), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return KeepTogether([tb, Spacer(1, 7)])


def findings_pdf(t: Dataset, top: int = 3) -> bytes:
    fs = A.findings(t)[:top]
    company = t["plants"]["company"].iloc[0] if len(t["plants"]) else ""
    p = A.production(t)
    season = f"{p['date'].min():%d %b} to {p['date'].max():%d %b %Y}" if len(p) else ""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.6 * inch, rightMargin=0.6 * inch, topMargin=0.5 * inch,
                            bottomMargin=0.45 * inch, title=f"{company} plant performance findings", author="Plant Performance Analyst")
    total = sum(f.value_cad for f in fs)
    story = [
        Paragraph(f"{company}: three opportunities worth {A.fmt_money(total)} a season", H1),
        Paragraph(f"Plant performance review · {len(t['plants'])} asphalt plants · season {season} · "
                  f"{p['tonnes_produced'].sum():,.0f} t of mix · amounts in CAD", SUB),
        Spacer(1, 8),
        _kpi_table(t),
        Paragraph("Cell colour: green meets target, amber within 5%, red more than 5% away.", SMALL),
        Spacer(1, 9),
    ]
    story += [_finding_block(i, f) for i, f in enumerate(fs, start=1)]
    rest = A.findings(t)[top:]
    if rest:
        story.append(Paragraph("Also found: " + "; ".join(f"{f.plant}, {f.title.lower()} ({A.fmt_money(f.value_cad)})" for f in rest) + ".", BODY))
        story.append(Spacer(1, 4))
    story.append(Paragraph(
        "Next step: agree an owner and a date for each action at the next plant meeting, then track the KPI in the weekly "
        "report until it holds for a month. Values are estimates from one season of data and are meant for ranking, not budgets. "
        "Fictional data generated for a portfolio project.", SMALL))
    doc.build(story)
    return buf.getvalue()
