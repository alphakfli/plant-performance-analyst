"""Excel analysis workbook: KPI summary with live SUMIFS formulas, Pareto, MTBF/MTTR, cost, quality, load-out and
findings, plus the daily data as Excel tables ready for pivot tables."""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from plant_analyst import analysis as A
from plant_analyst.io import write_sheet
from plant_analyst.models import Dataset

GREEN_FILL = PatternFill("solid", fgColor="D5EFDF")
AMBER_FILL = PatternFill("solid", fgColor="FBEBCB")
RED_FILL = PatternFill("solid", fgColor="F8D7D7")
TITLE = Font(bold=True, size=14, color="1F3A5F")
NOTE = Font(italic=True, size=9, color="5B6770")


def _fmt(ws, col: int, fmt: str, first: int = 2, last: int | None = None) -> None:
    last = last or ws.max_row
    for r in range(first, last + 1):
        ws.cell(row=r, column=col).number_format = fmt


def _table(ws, name: str) -> None:
    ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"
    tab = Table(displayName=name, ref=ref)
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(tab)


def _status_rules(ws, rng: str) -> None:
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Green"'], fill=GREEN_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Amber"'], fill=AMBER_FILL))
    ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Red"'], fill=RED_FILL))


def excel_report(t: Dataset) -> bytes:
    wb = Workbook()
    company = t["plants"]["company"].iloc[0] if len(t["plants"]) else ""

    # ---- README
    ws = wb.active
    ws.title = "README"
    ws["A1"] = f"{company}: plant performance analysis"
    ws["A1"].font = TITLE
    lines = [
        "Fictional sample data. Amounts in CAD. One paving season.",
        "",
        "KPI formulas   KPIs per plant calculated live with SUMIFS / COUNTIFS / INDEX-MATCH over the Daily, Downtime, QC and Targets sheets.",
        "KPI summary    The same KPIs as values, with targets and Green / Amber / Red status.",
        "Monthly KPIs   Trend by plant and month.",
        "Pareto         Downtime by equipment with cumulative %, and chart.",
        "MTBF MTTR      Failures, mean run hours between failures and mean minutes to repair, per equipment.",
        "Cost per t     Cost per tonne by plant and category, and chart.",
        "Quality        QC pass rate, binder deviation, air voids and % out of spec by plant.",
        "Truck waits    Average wait at load-out by arrival hour and plant.",
        "Findings       Top opportunities with a $ value per season and the recommended action.",
        "Daily, Downtime, QC, Loadouts, Targets   Data as Excel tables (Insert > PivotTable works on them directly).",
        "",
        "Status: Green = meets target, Amber = within 5% of target, Red = more than 5% away.",
    ]
    for i, s in enumerate(lines, start=3):
        ws.cell(row=i, column=1, value=s)
    ws.column_dimensions["A"].width = 130

    # ---- data sheets first (formulas refer to them); moved to the end afterwards
    p = A.production(t)
    daily = p[["plant_id", "date", "month", "scheduled_hours", "run_hours", "equipment_downtime_minutes", "tonnes_produced",
               "fuel_m3", "aggregate_moisture_pct", "mix_temp_c", "binder_tonnes", "binder_design_t", "binder_giveaway_t",
               "binder_price"]].copy()
    wsd = wb.create_sheet("Daily")
    write_sheet(wsd, daily)
    _table(wsd, "tblDaily")
    n_d = len(daily) + 1

    d = A.downtime(t)
    dt = d[["event_id", "plant_id", "date", "start_time", "equipment_id", "equipment_name", "category", "reason", "minutes",
            "corrective_action", "root_cause_note", "is_failure"]]
    wse = wb.create_sheet("Downtime")
    write_sheet(wse, dt)
    _table(wse, "tblDowntime")
    n_e = len(dt) + 1

    q = A.quality(t)
    qc = q[["test_id", "plant_id", "date", "mix_id", "binder_content_pct", "binder_target_pct", "binder_dev", "air_voids_pct",
            "passing_4_75_pct", "passing_0_075_pct", "passed"]]
    wsq = wb.create_sheet("QC")
    write_sheet(wsq, qc)
    _table(wsq, "tblQC")
    n_q = len(qc) + 1

    k = A.loadouts(t)
    lo = k[["ticket_id", "plant_id", "date", "hauler_id", "mix_id", "tonnes", "arrival_time", "load_start", "load_end",
            "wait_min", "arrival_hour"]]
    wsl = wb.create_sheet("Loadouts")
    write_sheet(wsl, lo)
    _table(wsl, "tblLoadouts")
    n_l = len(lo) + 1

    wst = wb.create_sheet("Targets")
    write_sheet(wst, t["targets"])
    _table(wst, "tblTargets")
    n_t = len(t["targets"]) + 1

    wsc = wb.create_sheet("Costs")
    write_sheet(wsc, t["costs"])
    _table(wsc, "tblCosts")
    n_c = len(t["costs"]) + 1

    # ---- KPI formulas
    wf = wb.create_sheet("KPI formulas", 1)
    wf["A1"] = "KPIs per plant, calculated live from the data sheets"
    wf["A1"].font = TITLE
    wf["A2"] = "Change a value on Daily, Downtime, QC or Loadouts and these recalculate."
    wf["A2"].font = NOTE
    heads = ["plant_id", "Tonnes", "Run hours", "Scheduled hours", "Tonnes per run hour", "TPH target", "Uptime %",
             "Uptime target", "Fuel m3/t", "Fuel target", "Cost per t", "Cost target", "QC pass %", "QC target",
             "Avg truck wait min", "Wait target", "Binder giveaway t", "Binder giveaway CAD"]
    for j, h in enumerate(heads, start=1):
        c = wf.cell(row=4, column=j, value=h)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
    D = lambda col: f"Daily!${col}$2:${col}${n_d}"  # noqa: E731
    E = lambda col: f"Downtime!${col}$2:${col}${n_e}"  # noqa: E731
    Q = lambda col: f"QC!${col}$2:${col}${n_q}"  # noqa: E731
    L = lambda col: f"Loadouts!${col}$2:${col}${n_l}"  # noqa: E731
    T = lambda col: f"Targets!${col}$2:${col}${n_t}"  # noqa: E731
    C = lambda col: f"Costs!${col}$2:${col}${n_c}"  # noqa: E731

    def tgt(r, kpi):
        return f'=IFERROR(INDEX({T("C")},MATCH(1,INDEX(({T("A")}=$A{r})*({T("B")}="{kpi}"),0),0)),"")'

    plants = list(t["plants"]["plant_id"])
    for i, pid in enumerate(plants):
        r = 5 + i
        wf.cell(row=r, column=1, value=pid)
        f = {
            2: f"=SUMIFS({D('G')},{D('A')},$A{r})",
            3: f"=SUMIFS({D('E')},{D('A')},$A{r})",
            4: f"=SUMIFS({D('D')},{D('A')},$A{r})",
            5: f"=IFERROR(B{r}/C{r},\"\")",
            6: tgt(r, "Tonnes per run hour"),
            7: f"=IFERROR(100*(1-SUMIFS({E('I')},{E('B')},$A{r},{E('L')},TRUE)/60/D{r}),\"\")",
            8: tgt(r, "Uptime"),
            9: f"=IFERROR(SUMIFS({D('H')},{D('A')},$A{r})/B{r},\"\")",
            10: tgt(r, "Fuel per tonne"),
            11: f"=IFERROR(SUMIFS({C('D')},{C('A')},$A{r})/B{r},\"\")",
            12: tgt(r, "Cost per tonne"),
            13: f"=IFERROR(100*COUNTIFS({Q('B')},$A{r},{Q('K')},TRUE)/COUNTIFS({Q('B')},$A{r}),\"\")",
            14: tgt(r, "QC pass rate"),
            15: f"=IFERROR(AVERAGEIFS({L('J')},{L('B')},$A{r}),\"\")",
            16: tgt(r, "Truck wait at load-out"),
            17: f"=SUMIFS({D('M')},{D('A')},$A{r})",
            18: f"=SUMPRODUCT(({D('A')}=$A{r})*{D('M')}*{D('N')})",
        }
        for col, formula in f.items():
            wf.cell(row=r, column=col, value=formula)
    last = 4 + len(plants)
    for col, fmt in {2: "#,##0", 3: "#,##0", 4: "#,##0", 5: "0.0", 6: "0", 7: "0.0", 8: "0.0", 9: "0.00", 10: "0.00",
                     11: "0.00", 12: "0.00", 13: "0.0", 14: "0.0", 15: "0.0", 16: "0.0", 17: "#,##0", 18: "$#,##0"}.items():
        _fmt(wf, col, fmt, 5, last)
    # Colour actual vs target: higher-is-better (E,G,M) and lower-is-better (I,K,O)
    for a, b, higher in (("E", "F", True), ("G", "H", True), ("M", "N", True), ("I", "J", False), ("K", "L", False), ("O", "P", False)):
        rng = f"{a}5:{a}{last}"
        ok = f"{a}5>={b}5" if higher else f"{a}5<={b}5"
        wf.conditional_formatting.add(rng, FormulaRule(formula=[ok], fill=GREEN_FILL))
        wf.conditional_formatting.add(rng, FormulaRule(formula=[f"NOT({ok})"], fill=RED_FILL))
    for j in range(1, len(heads) + 1):
        wf.column_dimensions[get_column_letter(j)].width = 14
    wf.freeze_panes = "B5"

    # ---- KPI summary (values)
    kp = A.plant_kpis(t)
    cols = ["plant"]
    for kpi in A.KPI_UNITS:
        cols += [kpi, f"{kpi} target", f"{kpi} status"]
    ws = wb.create_sheet("KPI summary", 2)
    write_sheet(ws, kp[["plant", "Tonnes"] + cols[1:]].round(2))
    _status_rules(ws, f"A2:{get_column_letter(ws.max_column)}{ws.max_row}")

    # ---- Monthly KPIs
    m = A.monthly_kpis(t)
    ws = wb.create_sheet("Monthly KPIs", 3)
    write_sheet(ws, m.drop(columns=["plant_id"]).round({c: 2 for c in m.columns if c not in ("plant_id", "plant", "month")}))
    _fmt(ws, 2, "mmm yyyy")

    # ---- Pareto
    par = A.pareto(d, ["plant_id", "equipment_id", "equipment_name"]).round(2)
    ws = wb.create_sheet("Pareto", 4)
    write_sheet(ws, par)
    ch = BarChart()
    ch.title, ch.y_axis.title = "Downtime hours by equipment (top 12)", "Hours"
    top = min(13, ws.max_row)
    ch.add_data(Reference(ws, min_col=6, min_row=1, max_row=top), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=2, max_row=top))
    ln = LineChart()
    ln.add_data(Reference(ws, min_col=7, min_row=1, max_row=top), titles_from_data=True)
    ln.y_axis.axId, ln.y_axis.title = 200, "Cumulative %"
    ln.y_axis.crosses = "max"
    ch += ln
    ch.height, ch.width = 9, 22
    ws.add_chart(ch, "J2")

    # ---- MTBF MTTR
    ws = wb.create_sheet("MTBF MTTR", 5)
    write_sheet(ws, A.reliability(t).round(1))

    # ---- Cost per tonne
    cpt = A.cost_per_tonne(t).round(2)
    ws = wb.create_sheet("Cost per t", 6)
    write_sheet(ws, cpt)
    ch = BarChart()
    ch.type, ch.grouping, ch.overlap = "col", "stacked", 100
    ch.title, ch.y_axis.title = "Cost per tonne by category", "CAD/t"
    ch.add_data(Reference(ws, min_col=2, max_col=ws.max_column - 1, min_row=1, max_row=ws.max_row), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
    ch.height, ch.width = 9, 16
    ws.add_chart(ch, "J2")

    # ---- Quality
    ws = wb.create_sheet("Quality", 7)
    write_sheet(ws, A.qc_summary(t).round(2))

    # ---- Truck waits by hour
    wh = A.wait_by_hour(t).pivot(index="arrival_hour", columns="plant_id", values="avg_wait_min").round(1).reset_index()
    ws = wb.create_sheet("Truck waits", 8)
    write_sheet(ws, wh)
    ch = LineChart()
    ch.title, ch.y_axis.title, ch.x_axis.title = "Average wait at load-out by arrival hour", "Minutes", "Arrival hour"
    ch.add_data(Reference(ws, min_col=2, max_col=ws.max_column, min_row=1, max_row=ws.max_row), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
    ch.height, ch.width = 9, 16
    ws.add_chart(ch, "H2")

    # ---- Findings
    ws = wb.create_sheet("Findings", 9)
    fr = A.findings_frame(t)
    write_sheet(ws, fr, widths={"evidence": 80, "recommended_action": 60, "how_valued": 50, "finding": 40})
    _fmt(ws, 4, "$#,##0")
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")

    wb.properties.creator = wb.properties.lastModifiedBy = "openpyxl"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def findings_csv(t: Dataset) -> bytes:
    return A.findings_frame(t).to_csv(index=False).encode("utf-8")



