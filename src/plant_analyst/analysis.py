"""KPIs, downtime, energy, quality, load-out and findings. Every function takes a normalised dataset.

The analysis uses rows that pass the basic checks (for example, stops with positive minutes and QC tests with a
plausible binder content); rows with errors are left out until they are corrected in the Fix data screen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from plant_analyst.models import Dataset

STATUS_ORDER = ("Green", "Amber", "Red")
KPI_UNITS = {
    "Tonnes per run hour": "t/h", "Uptime": "%", "Fuel per tonne": "m³/t", "Cost per tonne": "CAD/t",
    "QC pass rate": "%", "Truck wait at load-out": "min",
}
KPI_BETTER = {"Tonnes per run hour": "Higher", "Uptime": "Higher", "Fuel per tonne": "Lower", "Cost per tonne": "Lower",
              "QC pass rate": "Higher", "Truck wait at load-out": "Lower"}


def fmt_money(v: float) -> str:
    v = float(v)
    if abs(v) >= 1e6:
        return f"${v / 1e6:,.2f}M"
    if abs(v) >= 1e4:
        return f"${v / 1e3:,.0f}k"
    return f"${v:,.0f}"


# ---------------------------------------------------------------- prepared frames
def plant_names(t: Dataset) -> dict[str, str]:
    return dict(zip(t["plants"]["plant_id"], t["plants"]["plant_name"], strict=True))


def plant_label(t: Dataset, pid: str) -> str:
    return f"{pid} {plant_names(t).get(pid, '')}".strip()


def price(t: Dataset, item: str, default: float = 0.0) -> float:
    pl = t["price_list"]
    m = pl[pl["item"].str.lower() == item.lower()].sort_values("valid_from")
    return float(m["price_cad"].iloc[-1]) if len(m) else default


def binder_price_by_month(t: Dataset) -> pd.Series:
    """Month (1..12) -> CAD per tonne of binder; months without a price use the latest earlier one."""
    pl = t["price_list"]
    m = pl[pl["item"].str.lower() == "asphalt binder"].dropna(subset=["valid_from"]).sort_values("valid_from")
    if m.empty:
        return pd.Series(900.0, index=range(1, 13))
    s = pd.Series(m["price_cad"].values, index=m["valid_from"].dt.month.values)
    return s[~s.index.duplicated(keep="last")].reindex(range(1, 13)).ffill().bfill()


def production(t: Dataset) -> pd.DataFrame:
    """Plant-day production joined to energy, with derived rates. Run hours are capped at scheduled hours."""
    p = t["daily_production"].copy()
    p = p[p["tonnes_produced"].notna() & (p["tonnes_produced"] >= 0)]
    p["run_hours"] = p[["run_hours", "scheduled_hours"]].min(axis=1)
    e = t["energy"].drop_duplicates(["plant_id", "date"])
    p = p.merge(e, on=["plant_id", "date"], how="left")
    p["month"] = p["date"].dt.to_period("M").dt.to_timestamp()
    p["tph"] = p["tonnes_produced"] / p["run_hours"].where(p["run_hours"] > 0)
    p["fuel_per_t"] = p["fuel_m3"] / p["tonnes_produced"].where(p["tonnes_produced"] > 0)
    p["binder_design_t"] = p["tonnes_produced"] * p["binder_design_pct"] / 100
    p["binder_giveaway_t"] = p["binder_tonnes"] - p["binder_design_t"]
    p["binder_price"] = p["date"].dt.month.map(binder_price_by_month(t))
    p["binder_giveaway_cad"] = p["binder_giveaway_t"] * p["binder_price"]
    return p


def downtime(t: Dataset) -> pd.DataFrame:
    d = t["downtime_events"].copy()
    d = d[d["minutes"].notna() & (d["minutes"] > 0)]
    eq = t["equipment"][["equipment_id", "equipment_name", "equipment_type"]]
    d = d.merge(eq, on="equipment_id", how="left")
    d["equipment_id"] = d["equipment_id"].replace("", "(none)")
    d["equipment_name"] = d["equipment_name"].fillna("(unknown equipment)")
    d["equipment_type"] = d["equipment_type"].fillna("(unknown)")
    d["is_failure"] = d["category"] != "External"
    d["week"] = d["date"].dt.to_period("W-SUN").dt.start_time
    d["month"] = d["date"].dt.to_period("M").dt.to_timestamp()
    return d.sort_values(["plant_id", "start_time"]).reset_index(drop=True)


def quality(t: Dataset) -> pd.DataFrame:
    q = t["qc_tests"].merge(t["mix_designs"], on="mix_id", how="inner")
    q = q[q["binder_content_pct"].between(2, 10)].copy()
    q["binder_dev"] = q["binder_content_pct"] - q["binder_target_pct"]
    q["binder_ok"] = q["binder_content_pct"].between(q["binder_lower_pct"], q["binder_upper_pct"])
    q["voids_ok"] = q["air_voids_pct"].between(q["air_voids_lower_pct"], q["air_voids_upper_pct"])
    q["p475_ok"] = q["passing_4_75_pct"].between(q["passing_4_75_lower_pct"], q["passing_4_75_upper_pct"])
    q["p0075_ok"] = q["passing_0_075_pct"].between(q["passing_0_075_lower_pct"], q["passing_0_075_upper_pct"])
    q["passed"] = q[["binder_ok", "voids_ok", "p475_ok", "p0075_ok"]].all(axis=1)
    q["month"] = q["date"].dt.to_period("M").dt.to_timestamp()
    return q.sort_values(["plant_id", "sample_time"]).reset_index(drop=True)


def loadouts(t: Dataset) -> pd.DataFrame:
    k = t["truck_loadouts"].copy()
    k = k[k[["arrival_time", "load_start", "load_end"]].notna().all(axis=1)]
    k = k[(k["load_start"] >= k["arrival_time"]) & (k["load_end"] >= k["load_start"])].copy()
    k["wait_min"] = (k["load_start"] - k["arrival_time"]).dt.total_seconds() / 60
    k["load_min"] = (k["load_end"] - k["load_start"]).dt.total_seconds() / 60
    k["arrival_hour"] = k["arrival_time"].dt.hour
    k["month"] = k["date"].dt.to_period("M").dt.to_timestamp()
    return k


def target(t: Dataset, pid: str, kpi: str) -> float | None:
    tg = t["targets"]
    m = tg[(tg["plant_id"] == pid) & (tg["kpi"] == kpi)]
    return float(m["target"].iloc[0]) if len(m) else None


def status(actual: float, tgt: float | None, better: str, amber_band: float = 0.05) -> str:
    if tgt is None or pd.isna(actual) or pd.isna(tgt):
        return ""
    gap = (actual - tgt) / abs(tgt) if tgt else 0.0
    if better == "Lower":
        gap = -gap
    return "Green" if gap >= 0 else "Amber" if gap >= -amber_band else "Red"


# ---------------------------------------------------------------- KPIs
def _kpi_values(p: pd.DataFrame, d: pd.DataFrame, q: pd.DataFrame, k: pd.DataFrame, c: pd.DataFrame) -> dict[str, float]:
    tonnes = p["tonnes_produced"].sum()
    sched = p["scheduled_hours"].sum()
    eq_min = d.loc[d["is_failure"], "minutes"].sum()
    return {
        "Tonnes": tonnes,
        "Tonnes per run hour": tonnes / p["run_hours"].sum() if p["run_hours"].sum() else np.nan,
        "Uptime": 100 * (1 - eq_min / 60 / sched) if sched else np.nan,
        "Fuel per tonne": p["fuel_m3"].sum() / tonnes if tonnes else np.nan,
        "Cost per tonne": c["amount_cad"].sum() / tonnes if tonnes else np.nan,
        "QC pass rate": 100 * q["passed"].mean() if len(q) else np.nan,
        "Truck wait at load-out": k["wait_min"].mean() if len(k) else np.nan,
    }


def plant_kpis(t: Dataset) -> pd.DataFrame:
    """One row per plant: KPI actuals, targets and Green / Amber / Red status."""
    p, d, q, k, c = production(t), downtime(t), quality(t), loadouts(t), t["costs"]
    rows = []
    for pid in t["plants"]["plant_id"]:
        v = _kpi_values(p[p.plant_id == pid], d[d.plant_id == pid], q[q.plant_id == pid], k[k.plant_id == pid], c[c.plant_id == pid])
        row = {"plant_id": pid, "plant": plant_label(t, pid), "Tonnes": v.pop("Tonnes")}
        for kpi, val in v.items():
            tg = target(t, pid, kpi)
            row[kpi] = val
            row[f"{kpi} target"] = tg
            row[f"{kpi} status"] = status(val, tg, KPI_BETTER[kpi])
        rows.append(row)
    v = _kpi_values(p, d, q, k, c)
    row = {"plant_id": "ALL", "plant": "All plants", "Tonnes": v.pop("Tonnes")}
    for kpi, val in v.items():
        tgs = [target(t, pid, kpi) for pid in t["plants"]["plant_id"]]
        tgs = [x for x in tgs if x is not None]
        tg = float(np.mean(tgs)) if tgs and kpi != "Tonnes per run hour" else None
        row[kpi], row[f"{kpi} target"], row[f"{kpi} status"] = val, tg, status(val, tg, KPI_BETTER[kpi])
    rows.append(row)
    return pd.DataFrame(rows)


def monthly_kpis(t: Dataset) -> pd.DataFrame:
    p, d, q, k, c = production(t), downtime(t), quality(t), loadouts(t), t["costs"].copy()
    c["month"] = c["month"].dt.to_period("M").dt.to_timestamp()
    rows = []
    for (pid, month), g in p.groupby(["plant_id", "month"]):
        v = _kpi_values(g, d[(d.plant_id == pid) & (d.month == month)], q[(q.plant_id == pid) & (q.month == month)],
                        k[(k.plant_id == pid) & (k.month == month)], c[(c.plant_id == pid) & (c.month == month)])
        rows.append({"plant_id": pid, "plant": plant_label(t, pid), "month": month, **v})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- downtime
def pareto(d: pd.DataFrame, by: str) -> pd.DataFrame:
    g = d.groupby(by).agg(events=("minutes", "size"), minutes=("minutes", "sum")).sort_values("minutes", ascending=False)
    g["hours"] = g["minutes"] / 60
    g["cum_pct"] = 100 * g["minutes"].cumsum() / g["minutes"].sum() if g["minutes"].sum() else 0
    return g.reset_index()


def reliability(t: Dataset) -> pd.DataFrame:
    """MTBF (run hours between failures) and MTTR (minutes per failure) per equipment item."""
    d = downtime(t)
    d = d[d["is_failure"]]
    runh = production(t).groupby("plant_id")["run_hours"].sum()
    g = d.groupby(["plant_id", "equipment_id", "equipment_name"]).agg(failures=("minutes", "size"), minutes=("minutes", "sum"))
    g = g.reset_index()
    g["run_hours"] = g["plant_id"].map(runh)
    g["MTBF_h"] = g["run_hours"] / g["failures"]
    g["MTTR_min"] = g["minutes"] / g["failures"]
    g["downtime_h"] = g["minutes"] / 60
    return g.sort_values("minutes", ascending=False).reset_index(drop=True)


def repair_cycles(t: Dataset, equipment_id: str) -> pd.DataFrame:
    """Each major repair (corrective action starting 'Replaced') and what happened before the next one."""
    d = downtime(t)
    d = d[d["equipment_id"] == equipment_id].sort_values("start_time")
    rep = d[d["corrective_action"].str.lower().str.startswith("replaced")]
    if rep.empty:
        return pd.DataFrame(columns=["repair_date", "action", "days_to_next", "stops_before_next", "minutes_before_next"])
    rows = []
    dates = list(rep["date"]) + [None]
    for i, (_, r) in enumerate(rep.iterrows()):
        nxt = dates[i + 1]
        between = d[(d["date"] > r["date"]) & ((d["date"] < nxt) if nxt is not None else True)]
        rows.append({
            "repair_date": r["date"], "action": r["corrective_action"],
            "days_to_next": (nxt - r["date"]).days if nxt is not None else None,
            "stops_before_next": len(between), "minutes_before_next": between["minutes"].sum(),
            "note": r["root_cause_note"],
        })
    return pd.DataFrame(rows)


def repeat_offenders(t: Dataset, min_repairs: int = 3) -> pd.DataFrame:
    """Equipment that keeps failing after it was repaired: at least ``min_repairs`` major repairs in the season."""
    d = downtime(t)
    rep = d[d["corrective_action"].str.lower().str.startswith("replaced")]
    n = rep.groupby("equipment_id").size()
    rel = reliability(t).set_index("equipment_id")
    out = []
    for eq, cnt in n[n >= min_repairs].items():
        cyc = repair_cycles(t, eq)
        out.append({"equipment_id": eq, "equipment_name": rel.loc[eq, "equipment_name"] if eq in rel.index else eq,
                    "plant_id": eq.split("-")[0], "major_repairs": int(cnt),
                    "median_days_between": float(cyc["days_to_next"].dropna().median()) if cyc["days_to_next"].notna().any() else None,
                    "failures": int(rel.loc[eq, "failures"]) if eq in rel.index else 0,
                    "downtime_h": float(rel.loc[eq, "downtime_h"]) if eq in rel.index else 0.0})
    return pd.DataFrame(out).sort_values("downtime_h", ascending=False) if out else pd.DataFrame(out)


# ---------------------------------------------------------------- energy and cost
def energy_daily(t: Dataset) -> pd.DataFrame:
    p = production(t)
    p = p[p["tonnes_produced"] > 0].copy()
    p["wet"] = p["aggregate_moisture_pct"] > 4.5
    return p


def moisture_slopes(t: Dataset) -> pd.DataFrame:
    """Per plant: extra m³ of gas per tonne for each extra 1% of aggregate moisture (least-squares slope)."""
    e = energy_daily(t)
    rows = []
    for pid, g in e.dropna(subset=["aggregate_moisture_pct", "fuel_per_t"]).groupby("plant_id"):
        slope, icpt = np.polyfit(g["aggregate_moisture_pct"], g["fuel_per_t"], 1) if len(g) > 5 else (np.nan, np.nan)
        r = g[["aggregate_moisture_pct", "fuel_per_t"]].corr().iloc[0, 1] if len(g) > 5 else np.nan
        wet, dry = g[g["wet"]], g[~g["wet"]]
        rows.append({
            "plant_id": pid, "plant": plant_label(t, pid), "avg_moisture_pct": g["aggregate_moisture_pct"].mean(),
            "m3_per_t_per_pct": slope, "r": r, "wet_days": len(wet),
            "fuel_per_t_wet": wet["fuel_m3"].sum() / wet["tonnes_produced"].sum() if len(wet) else np.nan,
            "fuel_per_t_dry": dry["fuel_m3"].sum() / dry["tonnes_produced"].sum() if len(dry) else np.nan,
            "tph_wet": wet["tonnes_produced"].sum() / wet["run_hours"].sum() if len(wet) else np.nan,
            "tph_dry": dry["tonnes_produced"].sum() / dry["run_hours"].sum() if len(dry) else np.nan,
        })
    return pd.DataFrame(rows)


def cost_per_tonne(t: Dataset) -> pd.DataFrame:
    """Plant x cost category, CAD per tonne."""
    c = t["costs"].groupby(["plant_id", "cost_category"])["amount_cad"].sum().unstack(fill_value=0)
    tonnes = production(t).groupby("plant_id")["tonnes_produced"].sum()
    out = c.div(tonnes, axis=0)
    out["Total"] = out.sum(axis=1)
    return out.reset_index()


# ---------------------------------------------------------------- quality
QC_METRICS = {
    "binder_content_pct": ("Binder content, %", "binder_target_pct", "binder_lower_pct", "binder_upper_pct"),
    "air_voids_pct": ("Air voids, %", "air_voids_target_pct", "air_voids_lower_pct", "air_voids_upper_pct"),
    "passing_4_75_pct": ("Passing 4.75 mm, %", "passing_4_75_target_pct", "passing_4_75_lower_pct", "passing_4_75_upper_pct"),
    "passing_0_075_pct": ("Passing 0.075 mm, %", "passing_0_075_target_pct", "passing_0_075_lower_pct", "passing_0_075_upper_pct"),
}


def control_chart(q: pd.DataFrame, plant_id: str, mix_id: str, metric: str) -> tuple[pd.DataFrame, dict]:
    """Individuals chart: centre line, control limits (mean ± 2.66 × average moving range) and spec limits."""
    g = q[(q["plant_id"] == plant_id) & (q["mix_id"] == mix_id)].sort_values("sample_time").reset_index(drop=True)
    _label, tcol, lcol, ucol = QC_METRICS[metric]
    if g.empty:
        return g, {}
    x = g[metric]
    mr = x.diff().abs().mean()
    lim = {"mean": x.mean(), "ucl": x.mean() + 2.66 * mr, "lcl": x.mean() - 2.66 * mr,
           "target": g[tcol].iloc[0], "lsl": g[lcol].iloc[0], "usl": g[ucol].iloc[0], "sigma": mr / 1.128}
    sd = x.std(ddof=1)
    lim["cpk"] = min(lim["usl"] - lim["mean"], lim["mean"] - lim["lsl"]) / (3 * sd) if sd else np.nan
    g["out_of_spec"] = (x < lim["lsl"]) | (x > lim["usl"])
    g["out_of_control"] = (x < lim["lcl"]) | (x > lim["ucl"])
    return g, lim


def qc_summary(t: Dataset) -> pd.DataFrame:
    q = quality(t)
    g = q.groupby("plant_id").agg(
        tests=("passed", "size"), pass_rate=("passed", "mean"), binder_dev_avg=("binder_dev", "mean"),
        binder_out=("binder_ok", lambda s: 1 - s.mean()), voids_avg=("air_voids_pct", "mean"),
        voids_out=("voids_ok", lambda s: 1 - s.mean()), p475_out=("p475_ok", lambda s: 1 - s.mean()),
        p0075_out=("p0075_ok", lambda s: 1 - s.mean()),
    ).reset_index()
    for c in ("pass_rate", "binder_out", "voids_out", "p475_out", "p0075_out"):
        g[c] *= 100
    g.insert(1, "plant", g["plant_id"].map(lambda p: plant_label(t, p)))
    return g


# ---------------------------------------------------------------- load-out
def wait_by_hour(t: Dataset) -> pd.DataFrame:
    k = loadouts(t)
    return k.groupby(["plant_id", "arrival_hour"]).agg(loads=("wait_min", "size"), avg_wait_min=("wait_min", "mean")).reset_index()


# ---------------------------------------------------------------- findings
@dataclass
class Finding:
    key: str
    plant_id: str
    plant: str
    title: str
    value_cad: float
    evidence: list[str] = field(default_factory=list)
    action: str = ""
    basis: str = ""
    owner: str = ""


def _binder_finding(t: Dataset) -> Finding | None:
    p = production(t)
    g = p.groupby("plant_id").agg(giveaway_t=("binder_giveaway_t", "sum"), giveaway_cad=("binder_giveaway_cad", "sum"),
                                  tonnes=("tonnes_produced", "sum"))
    if g.empty or g["giveaway_t"].max() <= 0:
        return None
    pid = g["giveaway_t"].idxmax()
    r = g.loc[pid]
    qs = qc_summary(t).set_index("plant_id")
    others = qs.drop(index=pid, errors="ignore")
    dev = qs.loc[pid, "binder_dev_avg"] if pid in qs.index else np.nan
    if pd.isna(dev) or dev < 0.05:
        return None
    pct_over = 100 * r["giveaway_t"] / r["tonnes"]
    return Finding(
        "binder", pid, plant_label(t, pid), "Binder giveaway: mix runs richer than the design",
        float(r["giveaway_cad"]),
        [
            f"QC tests average {dev:+.2f} points of binder against the mix design ({int(qs.loc[pid, 'tests'])} tests); "
            f"other plants {others['binder_dev_avg'].mean():+.2f}.",
            f"Metered binder is {pct_over:.2f}% of every tonne above design: {r['giveaway_t']:,.0f} t of binder over "
            f"{r['tonnes']:,.0f} t of mix this season.",
            f"Air voids average {qs.loc[pid, 'voids_avg']:.2f}% (target 4.0%), and {qs.loc[pid, 'binder_out']:.0f}% of tests "
            f"are above the binder limit; QC pass rate {qs.loc[pid, 'pass_rate']:.0f}% vs {others['pass_rate'].mean():.0f}% elsewhere.",
        ],
        "Check the binder meter and pump calibration against the scale (temperature-corrected), re-target the plant to the "
        "design binder content, and add a daily binder-giveaway line to the plant report.",
        "Extra binder = metered binder − tonnes × design binder %, valued at the monthly binder price.",
        "Plant manager and QC lead",
    )


def _truck_finding(t: Dataset) -> Finding | None:
    k = loadouts(t)
    if k.empty:
        return None
    rate = price(t, "Truck standby", 110.0)
    rows = {}
    for pid, g in k.groupby("plant_id"):
        tgt = target(t, pid, "Truck wait at load-out") or 10.0
        rows[pid] = ((g["wait_min"] - tgt).clip(lower=0).sum() / 60, tgt, g)
    pid = max(rows, key=lambda p: rows[p][0])
    hours, tgt, g = rows[pid]
    others = k[k["plant_id"] != pid]
    am = g[g["arrival_hour"].between(5, 8)]
    lanes = t["plants"].set_index("plant_id").loc[pid, "loadout_lanes"]
    if g["wait_min"].mean() < 1.5 * max(tgt, others["wait_min"].mean() if len(others) else 0):
        return None
    return Finding(
        "trucks", pid, plant_label(t, pid), "Trucks wait too long at load-out in the morning peak",
        float(hours * rate),
        [
            f"Average wait {g['wait_min'].mean():.0f} min per load against a {tgt:.0f} min target; other plants "
            f"{others['wait_min'].mean():.0f} min.",
            f"Trucks arriving before 9:00 wait {am['wait_min'].mean():.0f} min on average; {100 * len(am) / len(g):.0f}% of "
            f"loads arrive then, on {int(lanes)} load-out lane{'s' if lanes != 1 else ''}.",
            f"{100 * (g['wait_min'] > 20).mean():.0f}% of {len(g):,} loads waited more than 20 min; "
            f"{hours:,.0f} truck hours above target this season.",
        ],
        "Book first loads in 15-minute slots with dispatch, start the plant 30 minutes earlier so silos hold mix before the "
        "first trucks, and price a second load-out lane against the standby cost.",
        f"Truck hours above the wait target × standby rate {fmt_money(rate)}/h.",
        "Plant manager and dispatch",
    )


def _downtime_finding(t: Dataset) -> Finding | None:
    rep = repeat_offenders(t)
    if rep.empty:
        return None
    eq = rep.iloc[0]
    pid = eq["plant_id"]
    d = downtime(t)
    dp = d[(d["plant_id"] == pid) & d["is_failure"]]
    cyc = repair_cycles(t, eq["equipment_id"])
    bags = cyc["action"].str.extract(r"(\d+)\s*bags", flags=re.IGNORECASE)[0].astype(float).sum()
    bag_cost = bags * price(t, "Baghouse filter bag", 95.0)
    linked = dp[(dp["equipment_id"] != eq["equipment_id"]) & dp["reason"].str.contains("draft", case=False)]
    lost_h = (d[d["equipment_id"] == eq["equipment_id"]]["minutes"].sum() + linked["minutes"].sum()) / 60
    crew = t["plants"].set_index("plant_id").loc[pid, "crew_size"]
    recover = lost_h * crew * price(t, "Plant labour (loaded)", 46.0) * 1.5
    k = t["targets"]
    up_t = k[(k.plant_id == pid) & (k.kpi == "Uptime")]["target"]
    kp = plant_kpis(t).set_index("plant_id")
    notes = [n for n in cyc["note"] if n]
    ev = [
        f"{eq['equipment_name']} is the top downtime item: {eq['failures']} stops, {eq['downtime_h']:.0f} h, "
        f"and {int(eq['major_repairs'])} major repairs; it fails again {eq['median_days_between']:.0f} days (median) after each repair.",
    ]
    if len(linked):
        rep_dates = pd.Series(sorted(cyc["repair_date"]))
        before = after = 0
        for dd in linked["date"]:
            nxt = rep_dates[rep_dates >= dd]
            prv = rep_dates[rep_dates < dd]
            before += bool(len(nxt)) and (nxt.iloc[0] - dd).days <= 7
            after += bool(len(prv)) and (dd - prv.iloc[-1]).days <= 7
        ev.append(f"{len(linked)} burner low-draft trips ({linked['minutes'].sum() / 60:.0f} h) follow the same cycle: "
                  f"{before} in the week before a bag change, {after} in the week after. The burner is a symptom of the "
                  "blinded baghouse, not a second problem.")
    ev.append(f"Plant uptime {kp.loc[pid, 'Uptime']:.1f}% vs target {float(up_t.iloc[0]) if len(up_t) else 95:.0f}%; "
              f"{int(bags)} filter bags replaced this season.")
    if notes:
        ev.append(f"Latest root-cause note: “{notes[-1]}”")
    return Finding(
        "downtime", pid, plant_label(t, pid), f"{eq['equipment_name']} failures come back after every repair",
        float(bag_cost + recover),
        ev,
        "Run a root-cause review with maintenance: fix the compressed-air drying at the pulse-jet header, check pulse valves "
        "and timers, then trend baghouse differential pressure daily so bags are cleaned before the burner trips.",
        "Filter bags replaced × bag price, plus overtime at 1.5× to recover the lost run hours of the baghouse and linked "
        "burner stops. Lost sales and contractor call-outs are not counted.",
        "Maintenance lead",
    )


def _moisture_finding(t: Dataset) -> Finding | None:
    s = moisture_slopes(t)
    if s.empty:
        return None
    s = s.set_index("plant_id")
    pid = s["avg_moisture_pct"].idxmax()
    peers = s.drop(index=pid)
    gap = s.loc[pid, "avg_moisture_pct"] - peers["avg_moisture_pct"].mean()
    slope = s.loc[pid, "m3_per_t_per_pct"]
    if gap < 0.4 or not slope or slope <= 0:
        return None
    e = energy_daily(t)
    ep = e[e["plant_id"] == pid]
    tonnes = ep["tonnes_produced"].sum()
    gas = gap * slope * tonnes * price(t, "Natural gas", 0.30)
    wet = ep[ep["wet"]]
    extra_h = 0.0
    if len(wet) and s.loc[pid, "tph_dry"] and s.loc[pid, "tph_wet"]:
        extra_h = wet["tonnes_produced"].sum() * (1 / s.loc[pid, "tph_wet"] - 1 / s.loc[pid, "tph_dry"])
    pl = t["plants"].set_index("plant_id")
    labour = extra_h * pl.loc[pid, "crew_size"] * price(t, "Plant labour (loaded)", 46.0)
    return Finding(
        "moisture", pid, plant_label(t, pid), "Wet aggregate after rain drives up fuel per tonne",
        float(gas + labour),
        [
            f"Aggregate moisture averages {s.loc[pid, 'avg_moisture_pct']:.1f}% vs {peers['avg_moisture_pct'].mean():.1f}% at the "
            f"other plants; sand storage: {pl.loc[pid, 'sand_storage'].lower()}.",
            f"Each extra 1% moisture costs {slope:.2f} m³ of gas per tonne (r = {s.loc[pid, 'r']:.2f}); on {int(s.loc[pid, 'wet_days'])} "
            f"wet days the plant burns {s.loc[pid, 'fuel_per_t_wet']:.2f} m³/t against {s.loc[pid, 'fuel_per_t_dry']:.2f} when dry.",
            f"Wet days also run at {s.loc[pid, 'tph_wet']:.0f} t/h instead of {s.loc[pid, 'tph_dry']:.0f} t/h: "
            f"about {extra_h:,.0f} extra run hours this season.",
        ],
        "Cover the sand stockpile (roof or tarps), slope the pad so it drains, load from the dry face, and log cold-feed "
        "moisture every morning.",
        "Moisture gap to the other plants × the plant's own fuel-moisture slope × tonnes × gas price, plus crew hours for "
        "the slower wet-day rate.",
        "Plant manager",
    )


def findings(t: Dataset) -> list[Finding]:
    """Top opportunities, largest first. Each value is for one season, from this dataset."""
    out = [f for f in (_binder_finding(t), _truck_finding(t), _downtime_finding(t), _moisture_finding(t)) if f]
    return sorted(out, key=lambda f: f.value_cad, reverse=True)


def findings_frame(t: Dataset) -> pd.DataFrame:
    return pd.DataFrame([
        {"rank": i + 1, "plant": f.plant, "finding": f.title, "value_cad_per_season": round(f.value_cad, -2),
         "evidence": " ".join(f.evidence), "recommended_action": f.action, "how_valued": f.basis, "owner": f.owner}
        for i, f in enumerate(findings(t))
    ])
