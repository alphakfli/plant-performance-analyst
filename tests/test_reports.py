"""Excel, PDF and Power BI exports build and contain what they should."""

import io
import json

from openpyxl import load_workbook

from plant_analyst.io import load_sample
from plant_analyst.powerbi import MEASURES, RELATIONSHIPS, write_powerbi
from plant_analyst.reports import excel_report, findings_pdf


def test_excel_report():
    data, _ = load_sample(inject_errors=False)
    wb = load_workbook(io.BytesIO(excel_report(data)))
    assert {"KPI formulas", "KPI summary", "Pareto", "MTBF MTTR", "Findings", "Daily"} <= set(wb.sheetnames)
    assert str(wb["KPI formulas"]["B5"].value).startswith("=SUMIFS(")
    assert "tblDaily" in wb["Daily"].tables


def test_pdf_is_one_page():
    data, _ = load_sample(inject_errors=False)
    pdf = findings_pdf(data)
    assert pdf[:4] == b"%PDF" and pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") + pdf.count(b"/Type /Page>") >= 1
    assert pdf.count(b"/Type /Pages") == 1


def test_powerbi_project(tmp_path):
    data, _ = load_sample(inject_errors=False)
    pbip = write_powerbi(data, tmp_path)
    assert json.loads(pbip.read_text())["artifacts"][0]["report"]["path"] == "PlantPerformance.Report"
    tdir = tmp_path / "PlantPerformance.SemanticModel" / "definition" / "tables"
    assert {p.stem for p in tdir.glob("*.tmdl")} == {"dim_plant", "dim_date", "dim_equipment", "dim_mix", "fact_production",
                                                    "fact_downtime", "fact_quality", "fact_cost", "fact_loadout"}
    rel = (tmp_path / "PlantPerformance.SemanticModel" / "definition" / "relationships.tmdl").read_text()
    assert rel.count("relationship ") == len(RELATIONSHIPS)
    for table, ms in MEASURES.items():
        text = (tdir / f"{table}.tmdl").read_text()
        for name, *_ in ms:
            assert name in text
    for f in (tmp_path / "data").glob("*.csv"):
        header = f.read_text().splitlines()[0].split(",")
        assert all(f"column {c}" in (tdir / f"{f.stem}.tmdl").read_text() for c in header)
