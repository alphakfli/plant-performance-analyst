"""Power BI export: a star schema as CSV files plus a Power BI Project (.pbip) whose semantic model (TMDL) loads them.

    facts:       fact_production (with energy), fact_downtime, fact_quality, fact_cost, fact_loadout
    dimensions:  dim_plant (with targets), dim_date (marked as date table), dim_equipment, dim_mix

The report part of the project holds empty, named pages; docs/powerbi-layout.md lists the visuals for each page.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pandas as pd

from plant_analyst import analysis as A
from plant_analyst.models import Dataset

PROJECT = "PlantPerformance"
DEFAULT_DATA_FOLDER = r"D:\Project\plant-performance-analyst\powerbi\data"
NS = uuid.UUID("6f1c2a7e-3d4b-4c55-9a1e-2b7d8e9f0a11")
PAGES = ["Overview", "Downtime", "Energy and cost", "Quality", "Load-out", "Findings"]


def _guid(*parts: str) -> str:
    return str(uuid.uuid5(NS, "/".join(parts)))


# ---------------------------------------------------------------- star schema
def star_schema(t: Dataset) -> dict[str, pd.DataFrame]:
    tg = t["targets"].pivot_table(index="plant_id", columns="kpi", values="target", aggfunc="first")
    tmap = {"Tonnes per run hour": "target_tph", "Uptime": "target_uptime_pct", "Fuel per tonne": "target_fuel_m3_t",
            "Cost per tonne": "target_cost_t", "QC pass rate": "target_qc_pass_pct", "Truck wait at load-out": "target_wait_min"}
    plant = t["plants"][["plant_id", "plant_name", "region", "plant_type", "rated_tph", "loadout_lanes", "sand_storage",
                         "crew_size"]].copy()
    plant["plant_label"] = plant["plant_id"] + " " + plant["plant_name"]
    for kpi, col in tmap.items():
        plant[col] = plant["plant_id"].map(tg[kpi]) if kpi in tg.columns else None
    plant["standby_rate_cad_h"] = A.price(t, "Truck standby", 110.0)

    cal = t["calendar"].copy()
    cal["month_start"] = cal["date"].dt.to_period("M").dt.to_timestamp()
    cal["week_start"] = cal["date"].dt.to_period("W-SUN").dt.start_time
    date = cal[["date", "year", "month", "month_name", "month_start", "iso_week", "week_start", "day_name", "is_weekend",
                "is_holiday", "holiday_name", "in_season", "rain_mm", "temp_high_c", "weather"]].copy()
    for c in ("is_weekend", "is_holiday", "in_season"):
        date[c] = date[c].astype(int)

    eq = t["equipment"].merge(plant[["plant_id", "plant_label"]], on="plant_id", how="left")
    eq["equipment_label"] = eq["equipment_id"] + " " + eq["equipment_name"]
    eq = eq[["equipment_id", "plant_id", "plant_label", "equipment_name", "equipment_label", "equipment_type", "criticality"]]
    mix = t["mix_designs"].copy()

    p = A.production(t)
    prod = p[["plant_id", "date", "scheduled_hours", "run_hours", "downtime_minutes", "equipment_downtime_minutes",
              "tonnes_produced", "binder_tonnes", "binder_design_t", "binder_giveaway_t", "binder_price", "fuel_m3",
              "electricity_kwh", "aggregate_moisture_pct", "mix_temp_c"]].copy()
    prod["wet_day"] = (p["aggregate_moisture_pct"] > 4.5).astype(int)

    d = A.downtime(t)
    dt = d[["event_id", "plant_id", "date", "equipment_id", "category", "reason", "minutes", "corrective_action",
            "root_cause_note"]].copy()
    dt["is_failure"] = d["is_failure"].astype(int)
    dt["start_hour"] = d["start_time"].dt.hour

    q = A.quality(t)
    qc = q[["test_id", "plant_id", "date", "mix_id", "binder_content_pct", "binder_dev", "air_voids_pct", "passing_4_75_pct",
            "passing_0_075_pct"]].copy()
    for c in ("passed", "binder_ok", "voids_ok", "p475_ok", "p0075_ok"):
        qc[c] = q[c].astype(int)

    cost = t["costs"][["plant_id", "month", "cost_category", "amount_cad"]].rename(columns={"month": "month_start"})

    k = A.loadouts(t)
    lo = k[["ticket_id", "plant_id", "date", "hauler_id", "mix_id", "tonnes", "arrival_hour", "wait_min", "load_min"]].copy()
    lo[["wait_min", "load_min"]] = lo[["wait_min", "load_min"]].round(2)

    return {"dim_plant": plant, "dim_date": date, "dim_equipment": eq, "dim_mix": mix, "fact_production": prod,
            "fact_downtime": dt, "fact_quality": qc, "fact_cost": cost, "fact_loadout": lo}


# ---------------------------------------------------------------- TMDL
def _dtype(s: pd.Series) -> tuple[str, str]:
    """(TMDL dataType, Power Query type) for a column."""
    if pd.api.types.is_datetime64_any_dtype(s):
        return "dateTime", "type date"
    if pd.api.types.is_bool_dtype(s):
        return "boolean", "type logical"
    if pd.api.types.is_integer_dtype(s):
        return "int64", "Int64.Type"
    if pd.api.types.is_float_dtype(s):
        return "double", "type number"
    return "string", "type text"


KEYS = {"plant_id", "date", "equipment_id", "mix_id", "month_start", "event_id", "test_id", "ticket_id", "year", "month",
        "iso_week", "arrival_hour", "start_hour", "week_start"}

# table -> [(name, DAX, formatString, displayFolder)]
MEASURES: dict[str, list[tuple[str, str, str, str]]] = {
    "fact_production": [
        ("Tonnes", "SUM(fact_production[tonnes_produced])", "#,0", "Production"),
        ("Run Hours", "SUM(fact_production[run_hours])", "#,0.0", "Production"),
        ("Scheduled Hours", "SUM(fact_production[scheduled_hours])", "#,0.0", "Production"),
        ("Tonnes per Run Hour", "DIVIDE([Tonnes], [Run Hours])", "#,0.0", "Production"),
        ("Target TPH", "AVERAGE(dim_plant[target_tph])", "#,0", "Targets"),
        ("TPH vs Target", "[Tonnes per Run Hour] - [Target TPH]", "+#,0.0;-#,0.0;0", "Targets"),
        ("Fuel m3", "SUM(fact_production[fuel_m3])", "#,0", "Energy"),
        ("Fuel per Tonne", "DIVIDE([Fuel m3], [Tonnes])", "0.00", "Energy"),
        ("Target Fuel per Tonne", "AVERAGE(dim_plant[target_fuel_m3_t])", "0.00", "Targets"),
        ("Avg Moisture %", "DIVIDE(SUMX(fact_production, fact_production[aggregate_moisture_pct] * fact_production[tonnes_produced]), [Tonnes]) / 100", "0.0%", "Energy"),
        ("Avg Mix Temp C", "AVERAGE(fact_production[mix_temp_c])", "0.0", "Energy"),
        ("Wet Days", "SUM(fact_production[wet_day])", "#,0", "Energy"),
        ("Binder Giveaway t", "SUM(fact_production[binder_giveaway_t])", "#,0", "Quality"),
        ("Binder Giveaway CAD", "SUMX(fact_production, fact_production[binder_giveaway_t] * fact_production[binder_price])", "#,0", "Quality"),
        ("Binder Over Design %", "DIVIDE([Binder Giveaway t], [Tonnes])", "0.00%", "Quality"),
    ],
    "fact_downtime": [
        ("Downtime Minutes", "SUM(fact_downtime[minutes])", "#,0", "Downtime"),
        ("Downtime Hours", "[Downtime Minutes] / 60", "#,0.0", "Downtime"),
        ("Equipment Downtime Hours", "CALCULATE(SUM(fact_downtime[minutes]), fact_downtime[is_failure] = 1) / 60", "#,0.0", "Downtime"),
        ("Failures", "CALCULATE(COUNTROWS(fact_downtime), fact_downtime[is_failure] = 1)", "#,0", "Downtime"),
        ("MTTR min", "DIVIDE([Equipment Downtime Hours] * 60, [Failures])", "#,0.0", "Downtime"),
        ("MTBF h", "DIVIDE(CALCULATE([Run Hours], KEEPFILTERS(TREATAS(VALUES(dim_equipment[plant_id]), dim_plant[plant_id]))), [Failures])", "#,0.0", "Downtime"),
        ("Uptime %", "1 - DIVIDE([Equipment Downtime Hours], [Scheduled Hours])", "0.0%", "Downtime"),
        ("Target Uptime", "AVERAGE(dim_plant[target_uptime_pct]) / 100", "0.0%", "Targets"),
        ("Downtime Cumulative %", "VAR cur = [Downtime Minutes] VAR tbl = ADDCOLUMNS(ALLSELECTED(dim_equipment[equipment_label]), \"m\", [Downtime Minutes]) RETURN DIVIDE(SUMX(FILTER(tbl, [m] >= cur), [m]), SUMX(tbl, [m]))", "0%", "Downtime"),
    ],
    "fact_quality": [
        ("QC Tests", "COUNTROWS(fact_quality)", "#,0", "Quality"),
        ("QC Pass Rate", "DIVIDE(SUM(fact_quality[passed]), [QC Tests])", "0.0%", "Quality"),
        ("Target QC Pass", "AVERAGE(dim_plant[target_qc_pass_pct]) / 100", "0.0%", "Targets"),
        ("Avg Binder Deviation", "AVERAGE(fact_quality[binder_dev])", "+0.00;-0.00;0.00", "Quality"),
        ("Avg Binder %", "AVERAGE(fact_quality[binder_content_pct])", "0.00", "Quality"),
        ("Avg Air Voids %", "AVERAGE(fact_quality[air_voids_pct])", "0.00", "Quality"),
        ("Binder Out of Spec %", "1 - DIVIDE(SUM(fact_quality[binder_ok]), [QC Tests])", "0.0%", "Quality"),
    ],
    "fact_cost": [
        ("Total Cost CAD", "SUM(fact_cost[amount_cad])", "#,0", "Cost"),
        ("Cost per Tonne", "DIVIDE([Total Cost CAD], [Tonnes])", "0.00", "Cost"),
        ("Target Cost per Tonne", "AVERAGE(dim_plant[target_cost_t])", "0.00", "Targets"),
    ],
    "fact_loadout": [
        ("Loads", "COUNTROWS(fact_loadout)", "#,0", "Load-out"),
        ("Avg Truck Wait min", "AVERAGE(fact_loadout[wait_min])", "0.0", "Load-out"),
        ("Loads Waiting Over 20 min %", "DIVIDE(CALCULATE(COUNTROWS(fact_loadout), fact_loadout[wait_min] > 20), [Loads])", "0%", "Load-out"),
        ("Truck Hours Over Target", "SUMX(fact_loadout, MAX(0, fact_loadout[wait_min] - RELATED(dim_plant[target_wait_min]))) / 60", "#,0", "Load-out"),
        ("Standby Cost CAD", "SUMX(fact_loadout, MAX(0, fact_loadout[wait_min] - RELATED(dim_plant[target_wait_min])) / 60 * RELATED(dim_plant[standby_rate_cad_h]))", "#,0", "Load-out"),
        ("Target Wait min", "AVERAGE(dim_plant[target_wait_min])", "0", "Targets"),
    ],
}

RELATIONSHIPS = [
    ("fact_production", "plant_id", "dim_plant", "plant_id"),
    ("fact_production", "date", "dim_date", "date"),
    ("fact_downtime", "plant_id", "dim_plant", "plant_id"),
    ("fact_downtime", "date", "dim_date", "date"),
    ("fact_downtime", "equipment_id", "dim_equipment", "equipment_id"),
    ("fact_quality", "plant_id", "dim_plant", "plant_id"),
    ("fact_quality", "date", "dim_date", "date"),
    ("fact_quality", "mix_id", "dim_mix", "mix_id"),
    ("fact_cost", "plant_id", "dim_plant", "plant_id"),
    ("fact_cost", "month_start", "dim_date", "date"),
    ("fact_loadout", "plant_id", "dim_plant", "plant_id"),
    ("fact_loadout", "date", "dim_date", "date"),
    ("fact_loadout", "mix_id", "dim_mix", "mix_id"),
]


def _q(name: str) -> str:
    return f"'{name}'" if any(c in name for c in " .=:'-%") or name[0].isdigit() else name


def _table_tmdl(name: str, df: pd.DataFrame) -> str:
    L = [f"table {name}", f"\tlineageTag: {_guid('table', name)}"]
    if name == "dim_date":
        L.append("\tdataCategory: Time")
    L.append("")
    for mname, dax, fmt, folder in MEASURES.get(name, []):
        L += [f"\tmeasure {_q(mname)} = {dax}", f"\t\tformatString: {fmt}", f"\t\tdisplayFolder: {folder}",
              f"\t\tlineageTag: {_guid('measure', name, mname)}", ""]
    mtypes = []
    for col in df.columns:
        tm, mq = _dtype(df[col])
        mtypes.append((col, mq))
        L.append(f"\tcolumn {_q(col)}")
        L.append(f"\t\tdataType: {tm}")
        if tm == "dateTime":
            L.append("\t\tformatString: yyyy-mm-dd")
        if name == "dim_date" and col == "date":
            L.append("\t\tisKey")
        if col == "month_name" and name == "dim_date":
            L.append("\t\tsortByColumn: month")
        summ = "none" if (col in KEYS or tm in ("string", "dateTime", "boolean") or col.startswith("target_") or col.endswith("_pct")
                          or col in ("rated_tph", "loadout_lanes", "crew_size", "binder_price", "standby_rate_cad_h")) else "sum"
        L += [f"\t\tlineageTag: {_guid('column', name, col)}", f"\t\tsummarizeBy: {summ}", f"\t\tsourceColumn: {col}", ""]
    types = ", ".join(f'{{"{c}", {t}}}' for c, t in mtypes)
    L += [
        f"\tpartition {name} = m",
        "\t\tmode: import",
        "\t\tsource =",
        "\t\t\t\tlet",
        f'\t\t\t\t    Source = Csv.Document(File.Contents(DataFolder & "\\{name}.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "\t\t\t\t    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'\t\t\t\t    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")',
        "\t\t\t\tin",
        "\t\t\t\t    Typed",
        "",
        "\tannotation PBI_ResultType = Table",
        "",
    ]
    return "\n".join(L)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def write_powerbi(t: Dataset, out_dir: str | Path, data_folder: str = DEFAULT_DATA_FOLDER) -> Path:
    """Write powerbi/data/*.csv and the PlantPerformance.pbip project. Returns the .pbip path."""
    out = Path(out_dir)
    star = star_schema(t)
    (out / "data").mkdir(parents=True, exist_ok=True)
    for name, df in star.items():
        df.to_csv(out / "data" / f"{name}.csv", index=False, date_format="%Y-%m-%d")

    sm = out / f"{PROJECT}.SemanticModel"
    rp = out / f"{PROJECT}.Report"
    _write(out / f"{PROJECT}.pbip", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{PROJECT}.Report"}}], "settings": {"enableAutoRecovery": True},
    }, indent=2))
    _write(sm / "definition.pbism", json.dumps({"version": "4.0", "settings": {}}, indent=2))
    _write(sm / ".platform", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "SemanticModel", "displayName": PROJECT},
        "config": {"version": "2.0", "logicalId": _guid("logical", "model")},
    }, indent=2))
    _write(sm / "definition" / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    order = json.dumps(["DataFolder", *star.keys()])
    model = [
        "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        f"\tannotation PBI_QueryOrder = {order}", "", "\tannotation __PBI_TimeIntelligenceEnabled = 0", "",
    ] + [f"ref table {n}" for n in star] + [""]
    _write(sm / "definition" / "model.tmdl", "\n".join(model))
    folder = data_folder.replace('"', '""')
    _write(sm / "definition" / "expressions.tmdl", "\n".join([
        f'expression DataFolder = "{folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]',
        f"\tlineageTag: {_guid('expression', 'DataFolder')}", "", "\tannotation PBI_ResultType = Text", "",
    ]))
    rel = []
    for ft, fc, dt_, dc in RELATIONSHIPS:
        rel += [f"relationship {_guid('rel', ft, fc, dt_)}", f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {dt_}.{dc}", ""]
    _write(sm / "definition" / "relationships.tmdl", "\n".join(rel))
    for name, df in star.items():
        _write(sm / "definition" / "tables" / f"{name}.tmdl", _table_tmdl(name, df))

    # Report: named, empty pages (visuals per docs/powerbi-layout.md)
    _write(rp / "definition.pbir", json.dumps({
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{PROJECT}.SemanticModel"}},
    }, indent=2))
    _write(rp / ".platform", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Report", "displayName": PROJECT},
        "config": {"version": "2.0", "logicalId": _guid("logical", "report")},
    }, indent=2))
    sections = [{
        "config": "{}", "displayName": pg, "displayOption": 1, "filters": "[]", "height": 720.0,
        "name": f"ReportSection{i:02d}", "ordinal": i, "visualContainers": [], "width": 1280.0,
    } for i, pg in enumerate(PAGES)]
    _write(rp / "report.json", json.dumps({
        "config": json.dumps({"version": "5.43", "themeCollection": {}, "activeSectionIndex": 0}),
        "layoutOptimization": 0, "resourcePackages": [], "sections": sections,
    }, indent=2))
    _write(out / "measures.dax", "\n\n".join(
        f"// {tbl} / {folder}\n{m} =\n    {dax}" for tbl, ms in MEASURES.items() for m, dax, _f, folder in ms) + "\n")
    return out / f"{PROJECT}.pbip"
