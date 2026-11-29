"""Table schema, type normalisation and data validation.

A dataset is a plain ``dict[str, pandas.DataFrame]`` keyed by table name. ``normalize`` makes one table match the
schema (missing columns added, types coerced); ``validate_dataset`` lists what is wrong in plain words, so a plant
manager or the Fix data screen can correct it.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

Dataset = dict[str, pd.DataFrame]

# table -> [(column, type, default, description)]; the first column is the key shown in the Fix data screen
SCHEMA: dict[str, list[tuple[str, str, object, str]]] = {
    "plants": [
        ("plant_id", "str", "", "Plant code, e.g. P01"),
        ("plant_name", "str", "", "Plant name"),
        ("company", "str", "", "Company name"),
        ("region", "str", "", "Region"),
        ("plant_type", "str", "Drum", "Drum or Batch"),
        ("rated_tph", "float", 0.0, "Rated capacity, tonnes per hour"),
        ("loadout_lanes", "int", 1, "Truck load-out lanes under the silos"),
        ("sand_storage", "str", "", "Covered or Open stockpile"),
        ("aggregate_cost_per_t", "float", 0.0, "Delivered aggregate cost, CAD per tonne"),
        ("crew_size", "int", 0, "Plant crew per shift"),
        ("shift_start", "str", "06:00", "Normal start time"),
        ("fuel", "str", "Natural gas", "Burner fuel"),
    ],
    "equipment": [
        ("equipment_id", "str", "", "Equipment code, plant prefix, e.g. P02-BGH"),
        ("plant_id", "str", "", "Plant"),
        ("equipment_name", "str", "", "Equipment name"),
        ("equipment_type", "str", "", "Equipment group"),
        ("criticality", "str", "Medium", "High, Medium or Low"),
    ],
    "mix_designs": [
        ("mix_id", "str", "", "Mix code"),
        ("mix_name", "str", "", "Mix name"),
        ("layer", "str", "", "Surface, Binder or Base"),
        ("binder_grade", "str", "", "Performance grade of the binder"),
        ("binder_target_pct", "float", 0.0, "Design binder content, % by mass of mix"),
        ("binder_lower_pct", "float", 0.0, "Lower limit"),
        ("binder_upper_pct", "float", 0.0, "Upper limit"),
        ("air_voids_target_pct", "float", 4.0, "Design air voids, %"),
        ("air_voids_lower_pct", "float", 3.0, "Lower limit"),
        ("air_voids_upper_pct", "float", 5.0, "Upper limit"),
        ("passing_4_75_target_pct", "float", 0.0, "Design % passing the 4.75 mm sieve"),
        ("passing_4_75_lower_pct", "float", 0.0, "Lower limit"),
        ("passing_4_75_upper_pct", "float", 0.0, "Upper limit"),
        ("passing_0_075_target_pct", "float", 0.0, "Design % passing the 0.075 mm sieve"),
        ("passing_0_075_lower_pct", "float", 0.0, "Lower limit"),
        ("passing_0_075_upper_pct", "float", 0.0, "Upper limit"),
        ("max_aggregate_mm", "float", 0.0, "Nominal maximum aggregate size"),
        ("mix_temp_target_c", "float", 155.0, "Target discharge temperature, °C"),
    ],
    "calendar": [
        ("date", "date", None, "Calendar day"),
        ("year", "int", 0, ""),
        ("month", "int", 0, ""),
        ("month_name", "str", "", ""),
        ("iso_week", "int", 0, ""),
        ("day_name", "str", "", ""),
        ("is_weekend", "bool", False, ""),
        ("is_holiday", "bool", False, ""),
        ("holiday_name", "str", "", ""),
        ("in_season", "bool", False, "Inside the paving season"),
        ("rain_mm", "float", 0.0, "Rain that day, mm"),
        ("temp_high_c", "float", 0.0, "Daily high, °C"),
        ("temp_low_c", "float", 0.0, "Daily low, °C"),
        ("weather", "str", "", "Dry, Light rain, Rain, Heavy rain"),
    ],
    "daily_production": [
        ("plant_id", "str", "", "Plant"),
        ("date", "date", None, "Production day"),
        ("scheduled_hours", "float", 0.0, "Hours the plant was scheduled to run"),
        ("run_hours", "float", 0.0, "Hours actually making mix"),
        ("downtime_minutes", "float", 0.0, "All stops, including external"),
        ("equipment_downtime_minutes", "float", 0.0, "Equipment and process stops only"),
        ("tonnes_produced", "float", 0.0, "Tonnes of mix"),
        ("tonnes_surface", "float", 0.0, ""),
        ("tonnes_binder_course", "float", 0.0, ""),
        ("tonnes_base", "float", 0.0, ""),
        ("binder_tonnes", "float", 0.0, "Binder metered into the mix"),
        ("binder_design_pct", "float", 0.0, "Design binder content for the day's mix split"),
        ("rated_tph", "float", 0.0, "Rated capacity"),
    ],
    "energy": [
        ("plant_id", "str", "", "Plant"),
        ("date", "date", None, "Production day"),
        ("fuel_m3", "float", 0.0, "Natural gas, m³"),
        ("fuel_gj", "float", 0.0, "Natural gas, GJ"),
        ("electricity_kwh", "float", 0.0, "Electricity, kWh"),
        ("aggregate_moisture_pct", "float", 0.0, "Average cold-feed moisture, %"),
        ("mix_temp_c", "float", 0.0, "Average mix discharge temperature, °C"),
        ("ambient_temp_c", "float", 0.0, "Ambient temperature, °C"),
    ],
    "downtime_events": [
        ("event_id", "str", "", "Event number"),
        ("plant_id", "str", "", "Plant"),
        ("date", "date", None, "Day"),
        ("start_time", "datetime", None, "Stop started"),
        ("equipment_id", "str", "", "Equipment that stopped the plant"),
        ("category", "str", "", "Mechanical, Electrical, Process or External"),
        ("reason", "str", "", "Reason code"),
        ("minutes", "float", 0.0, "Minutes the plant was down"),
        ("corrective_action", "str", "", "What was done"),
        ("root_cause_note", "str", "", "Root-cause note, if any"),
    ],
    "qc_tests": [
        ("test_id", "str", "", "Test number"),
        ("plant_id", "str", "", "Plant"),
        ("date", "date", None, "Day"),
        ("sample_time", "datetime", None, "Sample taken"),
        ("mix_id", "str", "", "Mix sampled"),
        ("binder_content_pct", "float", 0.0, "Binder content by extraction or ignition, %"),
        ("air_voids_pct", "float", 0.0, "Air voids, %"),
        ("passing_4_75_pct", "float", 0.0, "% passing 4.75 mm"),
        ("passing_0_075_pct", "float", 0.0, "% passing 0.075 mm"),
    ],
    "truck_loadouts": [
        ("ticket_id", "str", "", "Scale ticket"),
        ("plant_id", "str", "", "Plant"),
        ("date", "date", None, "Day"),
        ("hauler_id", "str", "", "Hauler"),
        ("truck_id", "str", "", "Truck"),
        ("mix_id", "str", "", "Mix loaded"),
        ("tonnes", "float", 0.0, "Tonnes on the ticket"),
        ("arrival_time", "datetime", None, "Truck arrived at the gate"),
        ("load_start", "datetime", None, "Loading started under the silo"),
        ("load_end", "datetime", None, "Loading finished"),
    ],
    "costs": [
        ("plant_id", "str", "", "Plant"),
        ("month", "date", None, "First day of the month"),
        ("cost_category", "str", "", "Energy, Binder, Aggregates, Labour, Maintenance"),
        ("amount_cad", "float", 0.0, "Cost, CAD"),
        ("quantity", "float", None, "Quantity behind the cost"),
        ("unit", "str", "", "Unit of the quantity"),
    ],
    "price_list": [
        ("item", "str", "", "Priced item"),
        ("unit", "str", "", "Unit"),
        ("price_cad", "float", 0.0, "Price, CAD per unit"),
        ("valid_from", "date", None, "Valid from"),
    ],
    "targets": [
        ("plant_id", "str", "", "Plant"),
        ("kpi", "str", "", "KPI name"),
        ("target", "float", 0.0, "Target value"),
        ("unit", "str", "", "Unit"),
        ("better_when", "str", "Higher", "Higher or Lower"),
    ],
}

COST_CATEGORIES = ("Energy", "Binder", "Aggregates", "Labour", "Maintenance")
DOWNTIME_CATEGORIES = ("Mechanical", "Electrical", "Process", "External")
KPI_NAMES = ("Tonnes per run hour", "Uptime", "Fuel per tonne", "Cost per tonne", "QC pass rate", "Truck wait at load-out")


@dataclass(frozen=True)
class ValidationIssue:
    table: str
    severity: str  # "error" or "warning"
    message: str
    rows: int = 0


def empty_table(name: str) -> pd.DataFrame:
    return normalize(name, pd.DataFrame(columns=[c for c, *_ in SCHEMA[name]]))


def _bool(s: pd.Series) -> pd.Series:
    if s.dtype == bool:
        return s
    return s.astype(str).str.strip().str.lower().isin(("true", "1", "yes", "y"))


def normalize(name: str, df: pd.DataFrame | None) -> pd.DataFrame:
    """Return the table with schema columns first (in order), extra columns kept after, types coerced."""
    if df is None:
        df = pd.DataFrame()
    d = df.copy()
    d.columns = [str(c).strip().lower() for c in d.columns]
    for col, typ, default, _desc in SCHEMA[name]:
        if col not in d.columns:
            d[col] = default
        s = d[col]
        if typ == "str":
            d[col] = s.where(s.notna(), "").astype(str).str.strip().replace({"nan": "", "None": ""})
        elif typ == "float":
            d[col] = pd.to_numeric(s, errors="coerce")
        elif typ == "int":
            d[col] = pd.to_numeric(s, errors="coerce").fillna(0 if default is None else default).astype(int)
        elif typ == "bool":
            d[col] = _bool(s)
        elif typ == "date":
            d[col] = pd.to_datetime(s, errors="coerce").dt.normalize()
        elif typ == "datetime":
            d[col] = pd.to_datetime(s, errors="coerce")
    cols = [c for c, *_ in SCHEMA[name]]
    return d[cols + [c for c in d.columns if c not in cols]].reset_index(drop=True)


def normalize_all(raw: dict[str, pd.DataFrame]) -> Dataset:
    return {t: normalize(t, raw.get(t)) if t in raw else empty_table(t) for t in SCHEMA}


def _issue(out, table, sev, mask_or_n, msg):
    n = int(mask_or_n.sum()) if hasattr(mask_or_n, "sum") else int(mask_or_n)
    if n:
        out.append(ValidationIssue(table, sev, msg.format(n=n), n))


def validate_dataset(t: Dataset) -> list[ValidationIssue]:
    """Plain-language checks. Errors make a number wrong; warnings are worth a look."""
    out: list[ValidationIssue] = []
    for name in ("plants", "equipment", "mix_designs", "daily_production", "downtime_events", "qc_tests"):
        if t[name].empty:
            out.append(ValidationIssue(name, "error", f"Table {name} is empty or missing."))
    plants = set(t["plants"]["plant_id"])
    equip = set(t["equipment"]["equipment_id"])
    mixes = set(t["mix_designs"]["mix_id"])

    for name, key in (("plants", "plant_id"), ("equipment", "equipment_id"), ("mix_designs", "mix_id"),
                      ("downtime_events", "event_id"), ("qc_tests", "test_id"), ("truck_loadouts", "ticket_id")):
        df = t[name]
        _issue(out, name, "error", df[key] == "", f"{{n}} row(s) have no {key}.")
        _issue(out, name, "error", df[key].duplicated() & (df[key] != ""), f"{{n}} duplicate {key} value(s).")
    for name in ("equipment", "daily_production", "energy", "downtime_events", "qc_tests", "truck_loadouts", "costs", "targets"):
        df = t[name]
        if len(df):
            _issue(out, name, "error", ~df["plant_id"].isin(plants), "{n} row(s) refer to a plant that is not in plants.")

    pr = t["daily_production"]
    if len(pr):
        _issue(out, "daily_production", "error", pr["run_hours"] > pr["scheduled_hours"] + 1e-6,
               "{n} day(s) have more run hours than scheduled hours.")
        _issue(out, "daily_production", "error", pr["tonnes_produced"].isna() | (pr["tonnes_produced"] < 0),
               "{n} day(s) have missing or negative tonnes.")
        _issue(out, "daily_production", "error", pr.duplicated(["plant_id", "date"]), "{n} duplicate plant-day row(s).")
        tph = pr["tonnes_produced"] / pr["run_hours"].where(pr["run_hours"] > 0)
        _issue(out, "daily_production", "warning", tph > pr["rated_tph"] * 1.1,
               "{n} day(s) run faster than 110% of rated capacity; check tonnes or run hours.")

    en = t["energy"]
    if len(en):
        _issue(out, "energy", "error", (en["aggregate_moisture_pct"] < 0) | (en["aggregate_moisture_pct"] > 15),
               "{n} day(s) have aggregate moisture outside 0 to 15%.")
        _issue(out, "energy", "warning", (en["mix_temp_c"] < 110) | (en["mix_temp_c"] > 185),
               "{n} day(s) have a mix temperature outside 110 to 185 °C.")
        if len(pr):
            m = en.merge(pr[["plant_id", "date"]], how="left", indicator=True)
            _issue(out, "energy", "warning", m["_merge"] == "left_only", "{n} energy row(s) have no production day.")

    dt = t["downtime_events"]
    if len(dt):
        _issue(out, "downtime_events", "error", (dt["equipment_id"] != "") & ~dt["equipment_id"].isin(equip),
               "{n} event(s) refer to equipment that is not in the equipment list.")
        _issue(out, "downtime_events", "error", dt["equipment_id"] == "", "{n} event(s) have no equipment.")
        _issue(out, "downtime_events", "error", dt["minutes"].isna() | (dt["minutes"] <= 0),
               "{n} event(s) have zero, negative or missing minutes.")
        _issue(out, "downtime_events", "warning", dt["minutes"] > 720, "{n} event(s) last longer than 12 hours.")
        _issue(out, "downtime_events", "warning", ~dt["category"].isin(DOWNTIME_CATEGORIES),
               "{n} event(s) have a category other than " + ", ".join(DOWNTIME_CATEGORIES) + ".")
        if len(pr):
            s = dt[dt["minutes"] > 0].groupby(["plant_id", "date"])["minutes"].sum()
            p = pr.set_index(["plant_id", "date"])["downtime_minutes"]
            j = pd.concat([s.rename("events"), p.rename("prod")], axis=1).fillna(0)
            _issue(out, "downtime_events", "warning", (j["events"] - j["prod"]).abs() > 1,
                   "{n} plant-day(s) where event minutes do not add up to downtime_minutes in daily_production.")

    qc = t["qc_tests"]
    if len(qc):
        _issue(out, "qc_tests", "error", ~qc["mix_id"].isin(mixes), "{n} test(s) refer to a mix that is not in mix_designs.")
        _issue(out, "qc_tests", "error", (qc["binder_content_pct"] < 2) | (qc["binder_content_pct"] > 10),
               "{n} test(s) have binder content outside 2 to 10%; probably a typing error.")
        _issue(out, "qc_tests", "error", (qc["air_voids_pct"] < 0) | (qc["air_voids_pct"] > 15),
               "{n} test(s) have air voids outside 0 to 15%.")
        _issue(out, "qc_tests", "error", (qc["passing_4_75_pct"] < 0) | (qc["passing_4_75_pct"] > 100)
               | (qc["passing_0_075_pct"] < 0) | (qc["passing_0_075_pct"] > 100), "{n} test(s) have % passing outside 0 to 100.")

    tk = t["truck_loadouts"]
    if len(tk):
        _issue(out, "truck_loadouts", "error", tk["load_end"] < tk["load_start"], "{n} ticket(s) finish loading before they start.")
        _issue(out, "truck_loadouts", "error", tk["load_start"] < tk["arrival_time"], "{n} ticket(s) start loading before the truck arrived.")
        _issue(out, "truck_loadouts", "error", tk[["arrival_time", "load_start", "load_end"]].isna().any(axis=1),
               "{n} ticket(s) are missing a time.")
        _issue(out, "truck_loadouts", "warning", (tk["tonnes"] <= 0) | (tk["tonnes"] > 45), "{n} ticket(s) have tonnes outside 0 to 45.")

    md = t["mix_designs"]
    if len(md):
        _issue(out, "mix_designs", "error", md["binder_lower_pct"] >= md["binder_upper_pct"], "{n} mix(es) have binder limits the wrong way round.")
    co = t["costs"]
    if len(co):
        _issue(out, "costs", "warning", ~co["cost_category"].isin(COST_CATEGORIES),
               "{n} cost row(s) use a category other than " + ", ".join(COST_CATEGORIES) + ".")
        _issue(out, "costs", "error", co["amount_cad"].isna(), "{n} cost row(s) have no amount.")
    tg = t["targets"]
    if len(tg):
        _issue(out, "targets", "warning", ~tg["kpi"].isin(KPI_NAMES), "{n} target(s) use an unknown KPI name.")
    return out


def problem_rows(t: Dataset, name: str) -> pd.Series:
    """Rows of one table that break an error rule above (for the Fix data screen's 'only rows with problems' view)."""
    df = t[name]
    bad = pd.Series(False, index=df.index)
    if df.empty:
        return bad
    key = SCHEMA[name][0][0]
    bad |= df[key] == ""
    if name not in ("daily_production", "energy", "costs", "targets", "calendar", "price_list") and key in df:
        bad |= df[key].duplicated(keep=False) & (df[key] != "")
    if "plant_id" in df.columns and name != "plants":
        bad |= ~df["plant_id"].isin(set(t["plants"]["plant_id"]))
    if name == "daily_production":
        bad |= (df["run_hours"] > df["scheduled_hours"] + 1e-6) | df["tonnes_produced"].isna() | (df["tonnes_produced"] < 0)
    elif name == "energy":
        bad |= (df["aggregate_moisture_pct"] < 0) | (df["aggregate_moisture_pct"] > 15)
    elif name == "downtime_events":
        eq = set(t["equipment"]["equipment_id"])
        bad |= ~df["equipment_id"].isin(eq) | df["minutes"].isna() | (df["minutes"] <= 0)
    elif name == "qc_tests":
        bad |= ~df["mix_id"].isin(set(t["mix_designs"]["mix_id"]))
        bad |= (df["binder_content_pct"] < 2) | (df["binder_content_pct"] > 10) | (df["air_voids_pct"] < 0) | (df["air_voids_pct"] > 15)
    elif name == "truck_loadouts":
        bad |= (df["load_end"] < df["load_start"]) | (df["load_start"] < df["arrival_time"])
        bad |= df[["arrival_time", "load_start", "load_end"]].isna().any(axis=1)
    elif name == "mix_designs":
        bad |= df["binder_lower_pct"] >= df["binder_upper_pct"]
    elif name == "costs":
        bad |= df["amount_cad"].isna()
    return bad
