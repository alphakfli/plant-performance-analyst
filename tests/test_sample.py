"""The four problems built into the sample data must be visible with simple, plant-manager-level analysis."""

import pandas as pd
import pytest

from plant_analyst.sample import build_sample


@pytest.fixture(scope="module")
def t():
    return build_sample(inject_errors=False)


def test_deterministic():
    a, b = build_sample(), build_sample()
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name])


def test_reference_integrity(t):
    eq = set(t["equipment"]["equipment_id"])
    assert set(t["downtime_events"]["equipment_id"]) <= eq
    assert set(t["qc_tests"]["mix_id"]) <= set(t["mix_designs"]["mix_id"])
    assert (t["downtime_events"]["minutes"] > 0).all()
    pr = t["daily_production"]
    assert (pr["run_hours"] <= pr["scheduled_hours"]).all()
    shipped = t["truck_loadouts"].groupby(["plant_id", "date"])["tonnes"].sum().round(0)
    made = pr.set_index(["plant_id", "date"])["tonnes_produced"].round(0)
    assert (shipped - made).abs().max() <= 1


def test_wet_stockpile_fuel(t):
    e = t["energy"].merge(t["daily_production"][["plant_id", "date", "tonnes_produced"]])
    g = e.groupby("plant_id")
    m3_t = g["fuel_m3"].sum() / g["tonnes_produced"].sum()
    assert m3_t.idxmax() in ("P01", "P02")  # P02 is a batch plant, higher by design
    assert m3_t["P01"] > m3_t[["P03", "P04"]].max() * 1.05
    assert g["aggregate_moisture_pct"].mean().idxmax() == "P01"


def test_recurring_baghouse(t):
    dt = t["downtime_events"]
    top = dt.groupby("equipment_id")["minutes"].sum().sort_values(ascending=False)
    assert list(top.index[:2]) == ["P02-BGH", "P02-BRN"]
    assert (dt["corrective_action"].str.startswith("Replaced") & (dt["equipment_id"] == "P02-BGH")).sum() >= 6


def test_binder_giveaway(t):
    q = t["qc_tests"].merge(t["mix_designs"], on="mix_id")
    dev = (q["binder_content_pct"] - q["binder_target_pct"]).groupby(q["plant_id"]).mean()
    assert dev.idxmax() == "P03" and dev["P03"] > 0.1
    assert q.groupby("plant_id")["air_voids_pct"].mean().idxmin() == "P03"


def test_morning_truck_wait(t):
    tk = t["truck_loadouts"]
    wait = (pd.to_datetime(tk["load_start"]) - pd.to_datetime(tk["arrival_time"])).dt.total_seconds() / 60
    by_plant = wait.groupby(tk["plant_id"]).mean()
    assert by_plant.idxmax() == "P04" and by_plant["P04"] > 3 * by_plant.drop("P04").max()
    hour = pd.to_datetime(tk["arrival_time"]).dt.hour
    p04 = tk["plant_id"] == "P04"
    assert wait[p04 & hour.between(6, 8)].mean() > 2 * wait[p04 & (hour >= 11)].mean()


def test_injected_errors_present():
    t = build_sample(inject_errors=True)
    dt = t["downtime_events"]
    assert (dt["equipment_id"] == "").sum() == 2 and (dt["minutes"] < 0).sum() == 1
