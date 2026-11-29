"""Validation, KPIs and findings on the sample season."""

import pandas as pd
import pytest

from plant_analyst import analysis as A
from plant_analyst.io import apply_fixes, load_files, load_sample, workbook_bytes
from plant_analyst.models import problem_rows


@pytest.fixture(scope="module")
def clean():
    return load_sample(inject_errors=False)[0]


def test_clean_sample_has_no_errors():
    _, issues = load_sample(inject_errors=False)
    assert not [i for i in issues if i.severity == "error"]


def test_injected_errors_are_found_and_fixable():
    data, issues = load_sample(inject_errors=True)
    tables = {i.table for i in issues if i.severity == "error"}
    assert {"downtime_events", "qc_tests", "truck_loadouts", "daily_production"} <= tables
    dt = data["downtime_events"]
    bad = problem_rows(data, "downtime_events")
    assert bad.sum() == 4
    fixed = dt.copy()
    fixed.loc[bad, "equipment_id"] = fixed.loc[bad, "plant_id"] + "-CFB"
    fixed.loc[fixed["minutes"] < 0, "minutes"] = 45
    data2, issues2 = apply_fixes(data, {"downtime_events": fixed})
    assert not [i for i in issues2 if i.table == "downtime_events" and i.severity == "error"]


def test_workbook_round_trip(clean):
    data, issues = load_files({"x.xlsx": workbook_bytes(clean)})
    assert len(data["truck_loadouts"]) == len(clean["truck_loadouts"])
    assert not [i for i in issues if i.severity == "error"]


def test_kpis(clean):
    k = A.plant_kpis(clean).set_index("plant_id")
    assert k.loc["P02", "Uptime"] == k["Uptime"].min()
    assert k.loc["P04", "Truck wait at load-out"] == k["Truck wait at load-out"].max()
    assert k.loc["P03", "QC pass rate"] == k["QC pass rate"].min()
    assert k.loc["P04", "Truck wait at load-out status"] == "Red"
    assert abs(k.loc["ALL", "Tonnes"] - clean["daily_production"]["tonnes_produced"].sum()) < 1


def test_reliability_and_pareto(clean):
    rel = A.reliability(clean)
    assert rel.iloc[0]["equipment_id"] == "P02-BGH"
    par = A.pareto(A.downtime(clean), "equipment_id")
    assert par["cum_pct"].iloc[-1] == pytest.approx(100)


def test_control_chart(clean):
    g, lim = A.control_chart(A.quality(clean), "P03", "MIX-S12", "binder_content_pct")
    assert lim["mean"] > lim["target"] and lim["lcl"] < lim["mean"] < lim["ucl"]


def test_findings_cover_the_four_problems(clean):
    fs = {f.key: f for f in A.findings(clean)}
    assert set(fs) == {"binder", "trucks", "downtime", "moisture"}
    assert fs["binder"].plant_id == "P03" and fs["trucks"].plant_id == "P04"
    assert fs["downtime"].plant_id == "P02" and fs["moisture"].plant_id == "P01"
    assert all(f.value_cad > 10_000 for f in fs.values())
    assert isinstance(A.findings_frame(clean), pd.DataFrame)
