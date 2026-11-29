"""Deterministic fictional dataset: Northbridge Paving Materials, four asphalt plants, season April to November 2026.

Everything here is invented. Plant names, equipment, haulers and prices are made up and only meant to look
plausible. Four problems are built into the data so the analysis has something real to find:

1. P01 North Yard keeps its sand stockpile uncovered. After rain the aggregate is wetter, so the dryer burns more
   fuel per tonne and runs slower.
2. P02 Eastside has baghouse trouble that comes back after every bag change-out. A blinding baghouse also starves
   the burner of draft, so burner trips follow the same cycle. The real cause (wet compressed air at the pulse-jet
   header) only shows up as a note late in the season.
3. P03 River Road runs binder content above the mix design: most tests still pass, but every tonne carries extra
   binder, and air voids sit low.
4. P04 Westgate has one load-out lane and most trucks arrive in the first two hours, before the silos hold much
   mix, so morning waits are long.

``build_sample()`` returns a dict of DataFrames; ``write_sample()`` writes one CSV per table and one workbook.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

COMPANY = "Northbridge Paving Materials"
SEASON_START = date(2026, 4, 20)
SEASON_END = date(2026, 11, 20)
CAL_START = date(2026, 4, 1)
CAL_END = date(2026, 11, 30)

HOLIDAYS = {
    date(2026, 5, 18): "Victoria Day",
    date(2026, 7, 1): "Canada Day",
    date(2026, 8, 3): "Civic Holiday",
    date(2026, 9, 7): "Labour Day",
    date(2026, 10, 12): "Thanksgiving",
}

# plant_id, name, region, plant_type, rated_tph, loadout_lanes, sand_storage, aggregate_cost_per_t, crew_size
PLANTS = [
    ("P01", "North Yard", "North", "Drum", 300, 2, "Open stockpile", 17.40, 9),
    ("P02", "Eastside", "East", "Batch", 240, 2, "Covered", 18.10, 10),
    ("P03", "River Road", "Central", "Drum", 350, 3, "Covered", 16.20, 9),
    ("P04", "Westgate", "West", "Drum", 280, 1, "Covered", 17.80, 9),
]

# suffix, name, type, criticality, base weight for random failures
EQUIPMENT = [
    ("CFB", "Cold feed bins and collector belt", "Cold feed", "High", 1.2),
    ("RAP", "RAP feeder", "Cold feed", "Medium", 0.6),
    ("DRY", "Dryer drum", "Dryer", "High", 0.8),
    ("BRN", "Burner", "Burner", "High", 0.7),
    ("BGH", "Baghouse", "Emissions", "High", 0.6),
    ("DSC", "Drag slat conveyor", "Conveying", "High", 0.9),
    ("SIL", "Storage silos and gates", "Storage", "Medium", 0.7),
    ("ACS", "Binder tank and pump", "Binder system", "High", 0.5),
    ("SCL", "Load-out scale and ticketing", "Load-out", "Medium", 0.6),
    ("CTL", "Control room and PLC", "Controls", "High", 0.5),
]
BATCH_EXTRA = ("TWR", "Batch tower screens and pugmill", "Batch tower", "High", 0.8)

REASONS = {
    "Cold feed": [("Bin bridging", "Process"), ("Belt slip", "Mechanical"), ("Belt tear", "Mechanical")],
    "Dryer": [("Flight damage", "Mechanical"), ("Drive alarm", "Electrical")],
    "Burner": [("Flame failure", "Process"), ("Fuel valve fault", "Mechanical")],
    "Emissions": [("High differential pressure", "Process"), ("Screw conveyor jam", "Mechanical")],
    "Conveying": [("Chain break", "Mechanical"), ("Slat jam", "Mechanical")],
    "Storage": [("Gate stuck", "Mechanical"), ("Level sensor fault", "Electrical")],
    "Binder system": [("Binder pump fault", "Mechanical"), ("Meter out of calibration", "Process")],
    "Load-out": [("Scale fault", "Electrical"), ("Ticket system down", "Electrical")],
    "Controls": [("PLC communication loss", "Electrical"), ("Power dip", "Electrical")],
    "Batch tower": [("Screen blinding", "Process"), ("Pugmill tip wear", "Mechanical")],
}
QUICK_FIX = {
    "Bin bridging": "Cleared bin, rapped walls",
    "Belt slip": "Adjusted take-up tension",
    "Belt tear": "Vulcanized belt splice",
    "Flight damage": "Welded flights",
    "Drive alarm": "Reset drive, checked motor temperature",
    "Flame failure": "Reset burner, cleaned flame scanner",
    "Fuel valve fault": "Replaced fuel valve actuator",
    "High differential pressure": "Pulsed bags manually, reset",
    "Screw conveyor jam": "Cleared fines screw",
    "Chain break": "Replaced chain links",
    "Slat jam": "Cleared slat, checked guides",
    "Gate stuck": "Freed gate, greased cylinder",
    "Level sensor fault": "Cleaned level sensor",
    "Binder pump fault": "Reset pump, replaced coupling",
    "Meter out of calibration": "Recalibrated binder meter",
    "Scale fault": "Rezeroed scale",
    "Ticket system down": "Rebooted ticket PC",
    "PLC communication loss": "Reset PLC network switch",
    "Power dip": "Restarted motors in sequence",
    "Screen blinding": "Cleaned screen decks",
    "Pugmill tip wear": "Replaced pugmill tips",
}

# mix_id, name, layer, binder grade, binder target %, p4.75 target, p0.075 target, max size mm, share of tonnes
MIXES = [
    ("MIX-S12", "Surface course 12.5 mm", "Surface", "PG 58-28", 5.30, 58.0, 4.5, 12.5, 0.45),
    ("MIX-B19", "Binder course 19 mm", "Binder", "PG 58-28", 4.80, 48.0, 4.0, 19.0, 0.35),
    ("MIX-B25", "Base course 25 mm", "Base", "PG 52-34", 4.40, 40.0, 3.5, 25.0, 0.20),
]
BINDER_TOL = 0.30
VOIDS_TARGET, VOIDS_TOL = 4.0, 1.0
P475_TOL, P0075_TOL = 5.0, 1.0

GAS_PRICE = 0.30  # CAD per m3, delivered
GAS_GJ_PER_M3 = 0.0373
POWER_PRICE = 0.14  # CAD per kWh
LABOUR_RATE = 46.0  # CAD per hour, loaded
TRUCK_STANDBY_RATE = 110.0  # CAD per hour charged by haulers for waiting
BAG_PRICE = 95.0  # CAD per filter bag
MAINT_BASE_MONTHLY = 32_000.0
BINDER_PRICE_BY_MONTH = {4: 885, 5: 905, 6: 930, 7: 950, 8: 955, 9: 940, 10: 920, 11: 900}  # CAD per tonne


def _t(d: date, hours: float) -> datetime:
    return datetime(d.year, d.month, d.day) + timedelta(hours=hours)


def _calendar(rng: np.random.Generator) -> pd.DataFrame:
    rows, raining = [], False
    d = CAL_START
    while d <= CAL_END:
        doy = d.timetuple().tm_yday
        p_rain = 0.45 if raining else 0.24
        raining = rng.random() < p_rain
        rain = round(float(rng.gamma(0.9, 7.5)), 1) if raining else 0.0
        t_high = 16 + 12 * math.sin(2 * math.pi * (doy - 110) / 365) + rng.normal(0, 2.8) - (2.0 if rain > 5 else 0)
        t_low = t_high - rng.uniform(7, 12)
        weather = (
            "Dry" if rain == 0 else "Light rain" if rain < 4 else "Rain" if rain < 12 else "Heavy rain"
        )
        rows.append(
            {
                "date": d,
                "year": d.year,
                "month": d.month,
                "month_name": d.strftime("%b"),
                "iso_week": d.isocalendar()[1],
                "day_name": d.strftime("%a"),
                "is_weekend": d.weekday() >= 5,
                "is_holiday": d in HOLIDAYS,
                "holiday_name": HOLIDAYS.get(d, ""),
                "in_season": SEASON_START <= d <= SEASON_END,
                "rain_mm": rain,
                "temp_high_c": round(t_high, 1),
                "temp_low_c": round(t_low, 1),
                "weather": weather,
            }
        )
        d += timedelta(days=1)
    cal = pd.DataFrame(rows)
    # Rain index: today's rain plus a decaying memory of the last few days (how wet an open stockpile is).
    ri, out = 0.0, []
    for r in cal["rain_mm"]:
        ri = 0.55 * ri + r
        out.append(ri)
    cal["_rain_index"] = out
    return cal


def _equipment() -> pd.DataFrame:
    rows = []
    for pid, _name, _reg, ptype, *_ in PLANTS:
        eqs = EQUIPMENT + ([BATCH_EXTRA] if ptype == "Batch" else [])
        for suf, ename, etype, crit, _w in eqs:
            rows.append((f"{pid}-{suf}", pid, ename, etype, crit))
    return pd.DataFrame(rows, columns=["equipment_id", "plant_id", "equipment_name", "equipment_type", "criticality"])


def _random_events(rng, pid, d, sched_h, start_h, wet, eq_weights):
    """Ordinary breakdowns, the same for every plant (with a wet-bin extra at the open-stockpile plant)."""
    events = []
    n = rng.poisson(0.32)
    for _ in range(n):
        w = np.array([x[2] for x in eq_weights])
        suf, etype, _w = eq_weights[rng.choice(len(eq_weights), p=w / w.sum())]
        reason, cat = REASONS[etype][rng.integers(len(REASONS[etype]))]
        minutes = int(np.clip(rng.lognormal(math.log(32), 0.6), 8, 240))
        events.append((f"{pid}-{suf}", reason, cat, minutes, QUICK_FIX[reason], ""))
    if wet and rng.random() < 0.35:
        minutes = int(np.clip(rng.lognormal(math.log(28), 0.5), 10, 120))
        events.append((f"{pid}-CFB", "Bin bridging", "Process", minutes, "Cleared wet sand bin, rapped walls", ""))
    return events


def _p02_baghouse_events(rng, d, days_since, cycle_len, late_season):
    """Recurring baghouse blinding at P02: short pressure alarms and burner trips build up, then a bag change-out."""
    events, repaired = [], False
    if days_since >= cycle_len:
        bags = int(rng.integers(28, 46))
        note = "Bags blinded with damp fines; cause not confirmed"
        if late_season:
            note = "Water found in compressed air at pulse-jet header; air dryer suspected"
        events.append(("P02-BGH", "Bag failure - opacity alarm", "Process", int(rng.integers(180, 320)),
                       f"Replaced {bags} bags", note))
        repaired = True
        return events, repaired, bags
    p_dp = min(0.06 + 0.045 * days_since, 0.75)
    if rng.random() < p_dp:
        events.append(("P02-BGH", "High differential pressure", "Process", int(rng.integers(20, 70)),
                       QUICK_FIX["High differential pressure"], ""))
    p_trip = min(0.03 + 0.035 * days_since, 0.6)
    if rng.random() < p_trip:
        events.append(("P02-BRN", "Burner trip - low draft", "Process", int(rng.integers(15, 55)),
                       "Reset burner, purged", ""))
    return events, repaired, 0


def _queue(arrivals: list[float], service: list[float], lanes: int, ready_at: float) -> list[tuple[float, float]]:
    """First-come first-served load-out with a number of lanes. Times in hours. Returns (start, end) per truck."""
    free = [ready_at] * lanes
    out = []
    for a, s in zip(arrivals, service, strict=True):
        i = int(np.argmin(free))
        start = max(a, free[i])
        end = start + s
        free[i] = end
        out.append((start, end))
    return out


def build_sample(seed: int = 2026, inject_errors: bool = True) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    cal = _calendar(rng)
    equipment = _equipment()
    mixes = pd.DataFrame(
        [
            {
                "mix_id": m, "mix_name": nm, "layer": ly, "binder_grade": g,
                "binder_target_pct": bt, "binder_lower_pct": round(bt - BINDER_TOL, 2), "binder_upper_pct": round(bt + BINDER_TOL, 2),
                "air_voids_target_pct": VOIDS_TARGET, "air_voids_lower_pct": VOIDS_TARGET - VOIDS_TOL,
                "air_voids_upper_pct": VOIDS_TARGET + VOIDS_TOL,
                "passing_4_75_target_pct": p4, "passing_4_75_lower_pct": p4 - P475_TOL, "passing_4_75_upper_pct": p4 + P475_TOL,
                "passing_0_075_target_pct": p0, "passing_0_075_lower_pct": p0 - P0075_TOL,
                "passing_0_075_upper_pct": p0 + P0075_TOL,
                "max_aggregate_mm": mx, "mix_temp_target_c": 155,
            }
            for m, nm, ly, g, bt, p4, p0, mx, _s in MIXES
        ]
    )
    plants = pd.DataFrame(
        [
            {
                "plant_id": pid, "plant_name": nm, "company": COMPANY, "region": reg, "plant_type": pt,
                "rated_tph": tph, "loadout_lanes": lanes, "sand_storage": sand, "aggregate_cost_per_t": agg,
                "crew_size": crew, "shift_start": "06:00", "fuel": "Natural gas",
            }
            for pid, nm, reg, pt, tph, lanes, sand, agg, crew in PLANTS
        ]
    )

    prod_rows, energy_rows, dt_rows, qc_rows, truck_rows, bag_rows = [], [], [], [], [], []
    ev_no = qc_no = tk_no = 0
    mix_ids = [m[0] for m in MIXES]
    mix_share = np.array([m[8] for m in MIXES])
    mix_target = {m[0]: m[4] for m in MIXES}
    p475 = {m[0]: m[5] for m in MIXES}
    p0075 = {m[0]: m[6] for m in MIXES}

    p02_days_since, p02_cycle = 3, int(rng.integers(13, 19))

    for pid, _nm, _reg, ptype, rated, lanes, sand, _agg, _crew in PLANTS:
        eq_weights = [(suf, etype, w) for suf, _n, etype, _c, w in EQUIPMENT + ([BATCH_EXTRA] if ptype == "Batch" else [])]
        open_sand = sand == "Open stockpile"
        binder_bias = 0.15 if pid == "P03" else float(rng.normal(0, 0.02))
        eff = 1.06 if ptype == "Batch" else 1.0
        for _, c in cal.iterrows():
            d: date = c["date"]
            if not c["in_season"] or c["is_holiday"] or c["rain_mm"] >= 12 or c["temp_high_c"] < 4:
                continue
            if d.weekday() == 6:
                continue
            if d.weekday() == 5 and not (date(2026, 5, 16) <= d <= date(2026, 10, 10) and rng.random() < 0.45):
                continue
            peak = d.month in (6, 7, 8, 9)
            sched_h = 12.0 if peak else 10.5
            if c["rain_mm"] >= 4:
                sched_h = 6.0
            elif d.weekday() == 5:
                sched_h = 7.0
            start_h = 6.0

            # Aggregate moisture
            ri = c["_rain_index"]
            if open_sand:
                moisture = 3.4 + 0.2 * min(ri, 25) + rng.normal(0, 0.3)
            else:
                moisture = 3.0 + 0.02 * min(ri, 25) + rng.normal(0, 0.22)
            moisture = float(np.clip(moisture, 2.0, 8.5))
            wet = moisture > 5.0

            # Downtime events
            events = _random_events(rng, pid, d, sched_h, start_h, open_sand and wet, eq_weights)
            if pid == "P02":
                bag_events, repaired, bags = _p02_baghouse_events(rng, d, p02_days_since, p02_cycle, d >= date(2026, 10, 1))
                events += bag_events
                if repaired:
                    p02_days_since, p02_cycle = 0, int(rng.integers(12, 19))
                    bag_rows.append((pid, d, bags))
                else:
                    p02_days_since += 1
            if rng.random() < 0.05:
                events.append((f"{pid}-SIL", "Silos full - waiting for trucks", "External", int(rng.integers(20, 60)),
                               "Plant held until trucks returned", ""))
            total_dt = sum(e[3] for e in events)
            cap = int(sched_h * 60 * 0.6)
            if total_dt > cap:  # keep a day physically possible
                scale = cap / total_dt
                events = [(e[0], e[1], e[2], max(5, int(e[3] * scale)), e[4], e[5]) for e in events]
                total_dt = sum(e[3] for e in events)
            equip_dt = sum(e[3] for e in events if e[2] != "External")
            for e in events:
                ev_no += 1
                st = start_h + rng.uniform(0.2, max(0.3, sched_h - e[3] / 60 - 0.2))
                dt_rows.append(
                    {
                        "event_id": f"DT-{ev_no:05d}", "plant_id": pid, "date": d,
                        "start_time": _t(d, st).replace(second=0, microsecond=0), "equipment_id": e[0], "category": e[2],
                        "reason": e[1], "minutes": e[3], "corrective_action": e[4], "root_cause_note": e[5],
                    }
                )

            # Production
            available_h = sched_h - total_dt / 60
            run_h = available_h * rng.uniform(0.64, 0.84)  # the rest is waiting on paving demand
            rate = rng.normal(0.83, 0.03) * (1 - (0.035 * (moisture - 3.5) if moisture > 3.5 else 0))
            if c["rain_mm"] >= 4:
                rate *= 0.92
            tonnes = round(run_h * rated * rate, 1)
            split = rng.dirichlet(mix_share * 40)
            target_w = float(np.dot(split, [mix_target[m] for m in mix_ids]))
            binder_pct = target_w + binder_bias + rng.normal(0, 0.05)
            binder_t = round(tonnes * binder_pct / 100, 2)
            prod_rows.append(
                {
                    "plant_id": pid, "date": d, "scheduled_hours": sched_h, "run_hours": round(run_h, 2),
                    "downtime_minutes": total_dt, "equipment_downtime_minutes": equip_dt, "tonnes_produced": tonnes,
                    "tonnes_surface": round(tonnes * split[0], 1), "tonnes_binder_course": round(tonnes * split[1], 1),
                    "tonnes_base": round(tonnes - round(tonnes * split[0], 1) - round(tonnes * split[1], 1), 1),
                    "binder_tonnes": binder_t, "binder_design_pct": round(target_w, 3),
                    "rated_tph": rated,
                }
            )

            # Energy
            mix_temp = rng.normal(155.5, 3.0)
            ambient = c["temp_high_c"]
            m3_per_t = (
                7.1 * eff * (1 + 0.095 * (moisture - 3.0)) * (1 + 0.005 * (mix_temp - 155)) * (1 + 0.006 * (15 - ambient))
                * rng.normal(1.0, 0.03)
            )
            fuel = round(tonnes * m3_per_t, 0)
            energy_rows.append(
                {
                    "plant_id": pid, "date": d, "fuel_m3": fuel, "fuel_gj": round(fuel * GAS_GJ_PER_M3, 1),
                    "electricity_kwh": round(tonnes * rng.normal(4.6, 0.25) + sched_h * 110, 0),
                    "aggregate_moisture_pct": round(moisture, 2), "mix_temp_c": round(mix_temp, 1),
                    "ambient_temp_c": ambient,
                }
            )

            # QC tests: one per ~600 t, 1 to 4 a day
            n_tests = int(np.clip(math.ceil(tonnes / 600), 1, 4))
            for _ in range(n_tests):
                qc_no += 1
                m = mix_ids[rng.choice(3, p=split)]
                b = mix_target[m] + binder_bias + rng.normal(0, 0.12)
                voids = VOIDS_TARGET - 1.6 * (b - mix_target[m]) + rng.normal(0, 0.42)
                qc_rows.append(
                    {
                        "test_id": f"QC-{qc_no:05d}", "plant_id": pid, "date": d,
                        "sample_time": _t(d, start_h + rng.uniform(1, max(1.5, sched_h - 1))).replace(second=0, microsecond=0),
                        "mix_id": m, "binder_content_pct": round(b, 2), "air_voids_pct": round(voids, 2),
                        "passing_4_75_pct": round(p475[m] + rng.normal(0, 1.9), 1),
                        "passing_0_075_pct": round(p0075[m] + rng.normal(0, 0.38), 2),
                    }
                )

            # Truck load-outs
            n_loads = max(1, int(round(tonnes / rng.uniform(29, 33))))
            sizes = rng.uniform(26, 36, n_loads)
            sizes = np.round(sizes / sizes.sum() * tonnes, 1)
            sizes[-1] = round(tonnes - sizes[:-1].sum(), 1)
            end_h = start_h + sched_h
            if pid == "P04":  # city crews all want their first loads at once
                n_peak = int(round(n_loads * rng.uniform(0.36, 0.43)))
                peak = rng.uniform(start_h - 0.25, start_h + 2.25, n_peak)
            else:  # dispatch staggers the first loads over the morning
                n_peak = int(round(n_loads * 0.30))
                peak = rng.uniform(start_h + 0.3, start_h + 3.0, n_peak)
            rest = rng.uniform(start_h + 2.0, end_h - 0.3, n_loads - n_peak)
            arrivals = np.sort(np.concatenate([peak, rest]))
            # trucks often come back from the same job in small convoys
            for k in range(1, n_loads):
                if rng.random() < 0.35:
                    arrivals[k] = arrivals[k - 1] + rng.uniform(0.0, 0.04)
            arrivals = np.sort(arrivals).tolist()
            checkin = rng.uniform(0.02, 0.07, n_loads)  # 1 to 4 minutes at the gate and scale before loading
            service = rng.uniform(0.08, 0.13, n_loads).tolist()  # 5 to 8 minutes under the silo and on the scale
            ready = start_h + (0.35 if pid == "P04" else 0.3)
            slots = _queue([x + y for x, y in zip(arrivals, checkin, strict=True)], service, lanes, ready)
            loads_mix = rng.choice(mix_ids, size=n_loads, p=split)
            for a, (s, e), t, m in zip(arrivals, slots, sizes, loads_mix, strict=True):
                tk_no += 1
                truck_rows.append(
                    {
                        "ticket_id": f"TK-{tk_no:06d}", "plant_id": pid, "date": d,
                        "hauler_id": f"HAUL-{int(rng.integers(1, 9)):02d}", "truck_id": f"T-{int(rng.integers(100, 400))}",
                        "mix_id": m, "tonnes": float(t),
                        "arrival_time": _t(d, a).replace(microsecond=0), "load_start": _t(d, s).replace(microsecond=0),
                        "load_end": _t(d, e).replace(microsecond=0),
                    }
                )

    production = pd.DataFrame(prod_rows)
    energy = pd.DataFrame(energy_rows)
    downtime = pd.DataFrame(dt_rows)
    late = downtime.index[downtime["root_cause_note"].str.startswith("Water found")]
    downtime.loc[late[1:], "root_cause_note"] = "Air dryer replacement on order; bags still blinding"
    qc = pd.DataFrame(qc_rows)
    trucks = pd.DataFrame(truck_rows)

    costs = _costs(production, energy, downtime, pd.DataFrame(bag_rows, columns=["plant_id", "date", "bags"]), plants)
    prices = _price_list()
    targets = _targets(plants)

    tables = {
        "plants": plants,
        "equipment": equipment,
        "mix_designs": mixes,
        "calendar": cal.drop(columns=["_rain_index"]),
        "daily_production": production,
        "energy": energy,
        "downtime_events": downtime,
        "qc_tests": qc,
        "truck_loadouts": trucks,
        "costs": costs,
        "price_list": prices,
        "targets": targets,
    }
    if inject_errors:
        _inject_errors(tables)
    return tables


def _costs(production, energy, downtime, bags, plants) -> pd.DataFrame:
    p = production.merge(energy, on=["plant_id", "date"]).merge(plants[["plant_id", "aggregate_cost_per_t", "crew_size"]])
    p["month"] = pd.to_datetime(p["date"]).dt.to_period("M").dt.to_timestamp().dt.date
    p["binder_price"] = pd.to_datetime(p["date"]).dt.month.map(BINDER_PRICE_BY_MONTH)
    p["energy"] = p["fuel_m3"] * GAS_PRICE + p["electricity_kwh"] * POWER_PRICE
    p["binder"] = p["binder_tonnes"] * p["binder_price"]
    p["aggregates"] = (p["tonnes_produced"] - p["binder_tonnes"]) * p["aggregate_cost_per_t"]
    p["labour"] = p["crew_size"] * (p["scheduled_hours"] + 1.0) * LABOUR_RATE
    dt = downtime.copy()
    dt["month"] = pd.to_datetime(dt["date"]).dt.to_period("M").dt.to_timestamp().dt.date
    dt = dt[dt["category"] != "External"]
    repair = dt.groupby(["plant_id", "month"])["minutes"].sum().mul(15.0).rename("repair")  # parts and contractor, CAD per minute down
    rows = []
    for (pid, month), g in p.groupby(["plant_id", "month"]):
        bag_cost = 0.0
        if len(bags):
            b = bags[(bags["plant_id"] == pid) & (pd.to_datetime(bags["date"]).dt.to_period("M").dt.to_timestamp().dt.date == month)]
            bag_cost = float(b["bags"].sum() * BAG_PRICE + len(b) * 2_400)  # bags plus change-out crew
        maint = MAINT_BASE_MONTHLY + float(repair.get((pid, month), 0.0)) + bag_cost
        for cat, val, qty, unit in [
            ("Energy", g["energy"].sum(), g["fuel_m3"].sum(), "m3 gas"),
            ("Binder", g["binder"].sum(), g["binder_tonnes"].sum(), "t binder"),
            ("Aggregates", g["aggregates"].sum(), (g["tonnes_produced"] - g["binder_tonnes"]).sum(), "t aggregate"),
            ("Labour", g["labour"].sum(), (g["crew_size"] * (g["scheduled_hours"] + 1)).sum(), "labour h"),
            ("Maintenance", maint, None, ""),
        ]:
            rows.append({"plant_id": pid, "month": month, "cost_category": cat, "amount_cad": round(float(val), 2),
                         "quantity": None if qty is None else round(float(qty), 1), "unit": unit})
    return pd.DataFrame(rows)


def _price_list() -> pd.DataFrame:
    rows = [
        ("Natural gas", "m3", GAS_PRICE, "2026-04-01"),
        ("Electricity", "kWh", POWER_PRICE, "2026-04-01"),
        ("Plant labour (loaded)", "h", LABOUR_RATE, "2026-04-01"),
        ("Truck standby", "h", TRUCK_STANDBY_RATE, "2026-04-01"),
        ("Baghouse filter bag", "each", BAG_PRICE, "2026-04-01"),
    ]
    rows += [("Asphalt binder", "t", float(v), f"2026-{m:02d}-01") for m, v in BINDER_PRICE_BY_MONTH.items()]
    return pd.DataFrame(rows, columns=["item", "unit", "price_cad", "valid_from"])


def _targets(plants: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, p in plants.iterrows():
        rows += [
            (p["plant_id"], "Tonnes per run hour", round(p["rated_tph"] * 0.82), "t/h", "Higher"),
            (p["plant_id"], "Uptime", 95.0, "%", "Higher"),
            (p["plant_id"], "Fuel per tonne", 7.0 if p["plant_type"] == "Drum" else 7.4, "m3/t", "Lower"),
            (p["plant_id"], "Cost per tonne", 68.0, "CAD/t", "Lower"),
            (p["plant_id"], "QC pass rate", 95.0, "%", "Higher"),
            (p["plant_id"], "Truck wait at load-out", 10.0, "min", "Lower"),
        ]
    return pd.DataFrame(rows, columns=["plant_id", "kpi", "target", "unit", "better_when"])


def _inject_errors(t: dict[str, pd.DataFrame]) -> None:
    """A handful of typical data-entry mistakes, so the validation and Fix data screens have something to show."""
    dt, qc, tk, pr = t["downtime_events"], t["qc_tests"], t["truck_loadouts"], t["daily_production"]
    dt.loc[dt.index[40], "equipment_id"] = ""
    dt.loc[dt.index[311], "equipment_id"] = ""
    dt.loc[dt.index[150], "minutes"] = -45
    dt.loc[dt.index[220], "equipment_id"] = "P03-BGX"
    qc.loc[qc.index[500], "binder_content_pct"] = round(qc.loc[qc.index[500], "binder_content_pct"] * 10, 1)
    qc.loc[qc.index[900], "mix_id"] = "MIX-S12X"
    i = tk.index[1234]
    tk.loc[i, ["load_start", "load_end"]] = [tk.loc[i, "load_end"], tk.loc[i, "load_start"]]
    j = pr.index[77]
    pr.loc[j, "run_hours"] = round(pr.loc[j, "scheduled_hours"] + 1.5, 2)


def write_sample(out_dir: str | Path, seed: int = 2026, inject_errors: bool = True) -> dict[str, pd.DataFrame]:
    out = Path(out_dir)
    (out / "csv").mkdir(parents=True, exist_ok=True)
    tables = build_sample(seed=seed, inject_errors=inject_errors)
    for name, df in tables.items():
        df.to_csv(out / "csv" / f"{name}.csv", index=False)
    with pd.ExcelWriter(out / "sample_plant_data.xlsx", engine="openpyxl") as xw:
        for name, df in tables.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
        xw.book.properties.creator = "openpyxl"
        xw.book.properties.lastModifiedBy = "openpyxl"
    return tables
