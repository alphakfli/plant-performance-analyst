"""Plant Performance Analyst dashboard.  Run:  streamlit run app/streamlit_app.py"""

from __future__ import annotations

import inspect
import io
import sys
import tempfile
import zipfile
from pathlib import Path

# Allow running directly on Streamlit Community Cloud without prior pip install -e .
_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if _SRC.is_dir() and str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ui_common as ui  # noqa: E402  shared look with FlowLine and ShopFloor Planner

from plant_analyst import analysis as A
from plant_analyst.io import apply_fixes, fixable_tables, load_files, load_sample, table_frame, workbook_bytes
from plant_analyst.models import COST_CATEGORIES, DOWNTIME_CATEGORIES, SCHEMA, problem_rows
from plant_analyst.powerbi import write_powerbi
from plant_analyst.reports import excel_report, findings_csv, findings_pdf

st.set_page_config(page_title="Plant Performance Analyst — asphalt plants", page_icon="🏭", layout="wide")

_DF_KW = {"width": "stretch"} if "width" in inspect.signature(st.dataframe).parameters else {"use_container_width": True}
_PL_KW = {"width": "stretch"} if "width" in inspect.signature(st.plotly_chart).parameters else {"use_container_width": True}
_BT_KW = {"width": "stretch"} if "width" in inspect.signature(st.download_button).parameters else {"use_container_width": True}

PLANT_COLORS = ["#1F3A5F", "#2B6CB0", "#2C7A7B", "#805AD5", "#B7791F", "#718096"]
STATUS_BG = {"Green": "#D5EFDF", "Amber": "#FBEBCB", "Red": "#F8D7D7"}
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

ui.apply_css()


# ---------------------------------------------------------------- data
@st.cache_data(show_spinner="Building the sample season …")
def _sample(inject: bool):
    return load_sample(inject_errors=inject)


@st.cache_data(show_spinner="Reading your files …")
def _uploads(files: tuple[tuple[str, bytes], ...]):
    return load_files(dict(files))


with st.sidebar:
    st.header("Data")
    src = st.radio("Source", ["Sample company", "Upload workbook or CSVs"], label_visibility="collapsed")
    if src == "Sample company":
        inject = st.checkbox("Include a few typing errors", value=True,
                             help="The sample has 8 deliberate data-entry mistakes so Data check and Fix data have something to show.")
        data, issues = _sample(inject)
        src_key = f"sample:{inject}"
    else:
        up = st.file_uploader("One workbook (a sheet per table) or one CSV per table", type=["xlsx", "csv"], accept_multiple_files=True)
        tpl, _ = _sample(False)
        st.download_button("Sample workbook as a template", workbook_bytes(tpl), "plant_data_template.xlsx", mime=XLSX, **_BT_KW)
        if not up:
            st.info("Upload your data to begin, or switch back to **Sample company**.")
            st.stop()
        data, issues = _uploads(tuple((u.name, u.getvalue()) for u in up))
        src_key = "upload:" + "|".join(f"{u.name}:{u.size}" for u in up)

if st.session_state.get("fix_key") != src_key:
    st.session_state["fix_key"] = src_key
    st.session_state["fixes"] = {}
if st.session_state["fixes"]:
    data, issues = apply_fixes(data, st.session_state["fixes"])

all_plants = list(data["plants"]["plant_id"])
if not all_plants:
    st.error("The plants table is empty. Check the uploaded file.")
    st.stop()
names = A.plant_names(data)
color_of = {p: PLANT_COLORS[i % len(PLANT_COLORS)] for i, p in enumerate(all_plants)}
label_of = {p: f"{p} {names.get(p, '')}".strip() for p in all_plants}

with st.sidebar:
    st.header("Plants")
    sel = st.multiselect("Show plants", all_plants, default=all_plants, format_func=lambda p: label_of[p], label_visibility="collapsed")
    if not sel:
        st.warning("Pick at least one plant.")
        st.stop()
    st.caption("Fictional data: Northbridge Paving Materials is invented. Amounts in CAD.")


def _only(t: dict, plants: list[str]) -> dict:
    out = {}
    for k, df in t.items():
        out[k] = df[df["plant_id"].isin(plants)].reset_index(drop=True) if "plant_id" in df.columns else df
    return out


t = _only(data, sel)
n_err = sum(i.severity == "error" for i in issues)
company = data["plants"]["company"].iloc[0] or "Your company"
prod_all = A.production(t)
as_of = prod_all["date"].max() if len(prod_all) else pd.Timestamp.today()
ui.page_header(
    "Plant Performance Analyst", "Plant performance and analytics", company, as_of, "Season 2026",
    extras=[f"{len(sel)} of {len(all_plants)} plants", f"{prod_all['tonnes_produced'].sum():,.0f} t"],
)
if st.session_state["fixes"]:
    st.caption(f"✏️ {len(st.session_state['fixes'])} table(s) corrected in **Fix data** (this session).")
if n_err:
    st.warning(f"The data has {n_err} error(s); the rows involved are left out of the analysis. See **Data check** and **Fix data**.")


def _status_style(df: pd.DataFrame, status_cols: dict[str, str]):
    """Colour each KPI cell by the matching status column, then hide the status columns."""
    def colour(_row):
        out = []
        for c in df.columns:
            s = df.loc[_row.name, status_cols[c]] if c in status_cols else ""
            out.append(f"background-color: {STATUS_BG[s]}" if s in STATUS_BG else "")
        return out
    return df.style.apply(colour, axis=1)


def _sf(fig: go.Figure, height: int = 340) -> go.Figure:
    """Shared chart style, with room between the title and the legend."""
    ui.style_fig(fig, height=height)
    fig.update_layout(margin=dict(l=10, r=12, t=72, b=12), legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0))
    return fig


def _plant_bar(df: pd.DataFrame, value: str, target_col: str | None, title: str, fmt: str = ".1f", height: int = 300) -> go.Figure:
    """Dot per plant against its target (a dot plot, so the axis need not start at zero)."""
    fig = go.Figure()
    if target_col and df[target_col].notna().any():
        fig.add_trace(go.Scatter(x=df["plant"], y=df[target_col], mode="markers", name="Target",
                                 marker=dict(symbol="line-ew", size=44, line=dict(width=3, color=ui.RED))))
    fig.add_trace(go.Scatter(x=df["plant"], y=df[value], mode="markers+text", name="Actual",
                             marker=dict(size=18, color=[color_of.get(p, ui.NAVY) for p in df["plant_id"]]),
                             text=[format(v, fmt) for v in df[value]], textposition="middle right"))
    lo_, hi_ = pd.concat([df[value], df[target_col] if target_col else df[value]]).agg(["min", "max"])
    pad = (hi_ - lo_) * 0.25 or abs(hi_) * 0.05 or 1
    fig.update_layout(title=title, yaxis=dict(range=[lo_ - pad, hi_ + pad]))
    return _sf(fig, height=height)


tabs = st.tabs(["Overview", "Downtime", "Energy and cost", "Quality", "Load-out", "Findings", "Data check", "Fix data", "Export"])

# ============================================================== OVERVIEW
with tabs[0]:
    kp = A.plant_kpis(t)
    kp = kp[kp["plant_id"] != "ALL"] if len(sel) == 1 else kp
    tot = kp.iloc[-1]
    fmt = {"Tonnes per run hour": "{:.0f}", "Uptime": "{:.1f}%", "Fuel per tonne": "{:.2f} m³", "Cost per tonne": "${:.2f}",
           "QC pass rate": "{:.1f}%", "Truck wait at load-out": "{:.1f} min"}
    cols = st.columns(7)
    cols[0].metric("Tonnes", f"{tot['Tonnes'] / 1000:,.0f}k")
    for c, (k, f) in zip(cols[1:], fmt.items(), strict=True):
        tg = tot[f"{k} target"]
        delta = None
        if tg is not None and pd.notna(tg) and pd.notna(tot[k]):
            delta = f"{tot[k] - tg:+.1f} vs target" if k != "Fuel per tonne" else f"{tot[k] - tg:+.2f} vs target"
        c.metric(k, f.format(tot[k]), delta, delta_color="inverse" if A.KPI_BETTER[k] == "Lower" else "normal")

    st.subheader("Scorecard: each plant against its targets")
    cell_fmt = {"Tonnes per run hour": "{:.0f}", "Uptime": "{:.1f}%", "Fuel per tonne": "{:.2f}", "Cost per tonne": "${:.2f}",
                "QC pass rate": "{:.1f}%", "Truck wait at load-out": "{:.1f}"}
    show = pd.DataFrame({"Plant": kp["plant"], "Tonnes": kp["Tonnes"].map("{:,.0f}".format)})
    for k_, f_ in cell_fmt.items():
        tg_ = kp[f"{k_} target"]
        show[f"{k_} ({A.KPI_UNITS[k_]})"] = [
            f_.format(v) + (f"  ·  target {f_.format(g_)}" if g_ is not None and pd.notna(g_) else "") for v, g_ in zip(kp[k_], tg_, strict=True)]
        show[f"_{k_}"] = kp[f"{k_} status"].values
    status_cols = {f"{k_} ({A.KPI_UNITS[k_]})": f"_{k_}" for k_ in cell_fmt}
    sty = _status_style(show, status_cols).hide(axis="columns", subset=[f"_{k_}" for k_ in cell_fmt])
    st.dataframe(sty, hide_index=True, column_order=[c for c in show.columns if not c.startswith("_")], **_DF_KW)
    st.caption("Green meets target, amber is within 5% of target, red is more than 5% away. Uptime counts equipment and "
               "process stops; time waiting on paving demand is not downtime.")

    st.subheader("Plant vs plant")
    pk = kp[kp["plant_id"] != "ALL"]
    g1, g2, g3 = st.columns(3)
    g1.plotly_chart(_plant_bar(pk, "Uptime", "Uptime target", "Uptime, %"), **_PL_KW)
    g2.plotly_chart(_plant_bar(pk, "Fuel per tonne", "Fuel per tonne target", "Gas per tonne, m³", ".2f"), **_PL_KW)
    g3.plotly_chart(_plant_bar(pk, "Cost per tonne", "Cost per tonne target", "Cost per tonne, CAD", ".2f"), **_PL_KW)
    g4, g5, g6 = st.columns(3)
    pk2 = pk.assign(tph_pct=100 * pk["Tonnes per run hour"] / pk["plant_id"].map(data["plants"].set_index("plant_id")["rated_tph"]))
    g4.plotly_chart(_plant_bar(pk2, "tph_pct", None, "Tonnes per run hour, % of rated", ".0f"), **_PL_KW)
    g5.plotly_chart(_plant_bar(pk, "QC pass rate", "QC pass rate target", "QC pass rate, %"), **_PL_KW)
    g6.plotly_chart(_plant_bar(pk, "Truck wait at load-out", "Truck wait at load-out target", "Truck wait, min"), **_PL_KW)

    st.subheader("Monthly trend")
    mk = A.monthly_kpis(t)
    kpi = st.radio("KPI", list(fmt), horizontal=True, key="trend_kpi", label_visibility="collapsed")
    fig = go.Figure()
    for pid, g in mk.groupby("plant_id"):
        fig.add_trace(go.Scatter(x=g["month"], y=g[kpi], mode="lines+markers", name=label_of[pid], line=dict(color=color_of[pid], width=2)))
    tgs = [A.target(t, p, kpi) for p in sel]
    tgs = [x for x in tgs if x is not None]
    if tgs and kpi != "Tonnes per run hour":
        fig.add_hline(y=float(np.mean(tgs)), line=dict(color=ui.RED, dash="dash", width=1.2), annotation_text="target")
    fig.update_layout(title=f"{kpi} by month ({A.KPI_UNITS[kpi]})")
    st.plotly_chart(_sf(fig, 340), **_PL_KW)

# ============================================================== DOWNTIME
with tabs[1]:
    d = A.downtime(t)
    df_fail = d[d["is_failure"]]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Equipment downtime", f"{df_fail['minutes'].sum() / 60:,.0f} h")
    c2.metric("Stops", f"{len(df_fail):,}")
    rel = A.reliability(t)
    c3.metric("MTTR, all equipment", f"{df_fail['minutes'].mean():.0f} min" if len(df_fail) else "–")
    runh = prod_all["run_hours"].sum()
    c4.metric("MTBF, plant level", f"{runh / len(df_fail):.1f} run h" if len(df_fail) else "–")

    p1, p2 = st.columns(2)
    for col, by, title in ((p1, "equipment", "Pareto by equipment"), (p2, "reason", "Pareto by reason")):
        dd = df_fail.assign(equipment=df_fail["equipment_id"] + " " + df_fail["equipment_name"])
        par = A.pareto(dd, by).head(15)
        fig = go.Figure(go.Bar(x=par[by], y=par["hours"], marker_color=ui.NAVY, name="Hours"))
        fig.add_trace(go.Scatter(x=par[by], y=par["cum_pct"], yaxis="y2", mode="lines+markers", name="Cumulative %",
                                 line=dict(color=ui.AMBER, width=2)))
        fig.update_layout(title=title, yaxis=dict(title="Hours"),
                          yaxis2=dict(overlaying="y", side="right", range=[0, 105], title="Cumulative %", showgrid=False))
        col.plotly_chart(_sf(fig, 380), **_PL_KW)

    w = df_fail.groupby(["week", "plant_id"])["minutes"].sum().div(60).reset_index()
    fig = go.Figure()
    for pid, g in w.groupby("plant_id"):
        fig.add_trace(go.Bar(x=g["week"], y=g["minutes"], name=label_of[pid], marker_color=color_of[pid]))
    fig.update_layout(barmode="stack", title="Equipment downtime by week, hours")
    st.plotly_chart(_sf(fig, 300), **_PL_KW)

    st.subheader("MTBF and MTTR by equipment")
    r1, r2 = st.columns([1.1, 1])
    r1.dataframe(rel[["plant_id", "equipment_id", "equipment_name", "failures", "downtime_h", "MTBF_h", "MTTR_min"]].round(1),
                 hide_index=True, height=360, **_DF_KW)
    fig = go.Figure()
    for pid, g in rel.groupby("plant_id"):
        fig.add_trace(go.Scatter(x=g["MTBF_h"], y=g["MTTR_min"], mode="markers", name=label_of.get(pid, pid),
                                 marker=dict(size=np.clip(g["downtime_h"] * 1.2, 6, 60), color=color_of.get(pid, ui.NEUTRAL), opacity=0.7,
                                             line=dict(width=1, color="white")),
                                 text=g["equipment_id"] + " " + g["equipment_name"],
                                 hovertemplate="%{text}<br>MTBF %{x:.0f} h<br>MTTR %{y:.0f} min<extra></extra>"))
    fig.update_layout(title="Fails often (left) and takes long to fix (top); bubble = downtime hours",
                      xaxis=dict(title="MTBF, run hours (log)", type="log"), yaxis=dict(title="MTTR, minutes"))
    r2.plotly_chart(_sf(fig, 360), **_PL_KW)

    st.subheader("Repeat failures: equipment that fails again after it was repaired")
    rep = A.repeat_offenders(t)
    if rep.empty:
        st.info("No equipment with three or more major repairs in the selected plants.")
    else:
        st.dataframe(rep.round(1), hide_index=True, **_DF_KW)
        eq = st.selectbox("Look at the repair cycle of", list(rep["equipment_id"]),
                          format_func=lambda e: f"{e} {rep.set_index('equipment_id').loc[e, 'equipment_name']}")
        ev = d[(d["plant_id"] == eq.split("-")[0]) & d["is_failure"]].copy()
        ev["group"] = np.where(ev["equipment_id"] == eq, ev["reason"], "Other equipment: " + ev["equipment_type"])
        cyc = A.repair_cycles(t, eq)
        fig = go.Figure()
        for grp, g in ev[ev["equipment_id"] == eq].groupby("reason"):
            fig.add_trace(go.Scatter(x=g["start_time"], y=g["minutes"], mode="markers", name=grp, marker=dict(size=9)))
        linked = ev[(ev["equipment_id"] != eq) & ev["reason"].str.contains("draft", case=False)]
        if len(linked):
            fig.add_trace(go.Scatter(x=linked["start_time"], y=linked["minutes"], mode="markers", name="Burner low-draft trips",
                                     marker=dict(size=8, symbol="x", color=ui.AMBER)))
        for dte in cyc["repair_date"]:
            fig.add_vline(x=dte, line=dict(color=ui.RED, dash="dot", width=1))
        fig.update_layout(title="Stops by date; dotted lines are major repairs", yaxis_title="Minutes down")
        st.plotly_chart(_sf(fig, 340), **_PL_KW)
        st.dataframe(cyc.assign(repair_date=cyc["repair_date"].dt.date), hide_index=True, **_DF_KW)

    st.subheader("Root-cause notes")
    notes = d[d["root_cause_note"] != ""][["date", "plant_id", "equipment_id", "reason", "minutes", "corrective_action", "root_cause_note"]]
    if notes.empty:
        st.caption("No root-cause notes in the selected plants.")
    else:
        st.dataframe(notes, hide_index=True, **_DF_KW)

    st.subheader("Corrective action log")
    st.caption("Starts from the findings. Edit owners, dates and status here, then download the log (kept for this session).")
    if "action_log" not in st.session_state or st.session_state.get("action_log_key") != src_key:
        st.session_state["action_log_key"] = src_key
        st.session_state["action_log"] = pd.DataFrame([
            {"plant": f.plant, "issue": f.title, "corrective_action": f.action, "owner": f.owner,
             "due": (as_of + pd.Timedelta(days=30)).date(), "status": "Open"} for f in A.findings(data)])
    log = st.data_editor(st.session_state["action_log"], num_rows="dynamic", hide_index=True, key="action_editor",
                         column_config={"status": st.column_config.SelectboxColumn("status", options=["Open", "In progress", "Done", "Verified"]),
                                        "due": st.column_config.DateColumn("due", format="YYYY-MM-DD")}, **_DF_KW)
    st.download_button("Download action log (CSV)", log.to_csv(index=False).encode(), "corrective_actions.csv", "text/csv")

# ============================================================== ENERGY AND COST
with tabs[2]:
    e = A.energy_daily(t)
    sl = A.moisture_slopes(t)
    s1, s2 = st.columns(2)
    fig = go.Figure()
    for pid, g in e.groupby("plant_id"):
        fig.add_trace(go.Scatter(x=g["aggregate_moisture_pct"], y=g["fuel_per_t"], mode="markers", name=label_of[pid],
                                 marker=dict(color=color_of[pid], size=6, opacity=0.6)))
        r = sl.set_index("plant_id").loc[pid]
        if pd.notna(r["m3_per_t_per_pct"]):
            xs = np.linspace(g["aggregate_moisture_pct"].min(), g["aggregate_moisture_pct"].max(), 10)
            icpt = g["fuel_per_t"].mean() - r["m3_per_t_per_pct"] * g["aggregate_moisture_pct"].mean()
            fig.add_trace(go.Scatter(x=xs, y=icpt + r["m3_per_t_per_pct"] * xs, mode="lines", showlegend=False,
                                     line=dict(color=color_of[pid], width=2)))
    fig.update_layout(title="Gas per tonne vs aggregate moisture (one dot per plant-day)", xaxis_title="Aggregate moisture, %",
                      yaxis_title="m³ per tonne")
    s1.plotly_chart(_sf(fig, 380), **_PL_KW)
    fig = go.Figure()
    for pid, g in e.groupby("plant_id"):
        fig.add_trace(go.Scatter(x=g["mix_temp_c"], y=g["fuel_per_t"], mode="markers", name=label_of[pid],
                                 marker=dict(color=color_of[pid], size=6, opacity=0.6)))
    fig.update_layout(title="Gas per tonne vs mix temperature", xaxis_title="Mix temperature, °C", yaxis_title="m³ per tonne")
    s2.plotly_chart(_sf(fig, 380), **_PL_KW)
    st.dataframe(sl.drop(columns=["plant_id"]).rename(columns={
        "avg_moisture_pct": "avg moisture %", "m3_per_t_per_pct": "m³/t per 1% moisture", "fuel_per_t_wet": "m³/t wet days",
        "fuel_per_t_dry": "m³/t dry days", "tph_wet": "t/h wet days", "tph_dry": "t/h dry days"}).round(2), hide_index=True, **_DF_KW)
    st.caption("Wet day = aggregate moisture above 4.5%. The slope is a least-squares line through each plant's days.")

    pick = st.selectbox("Rain and moisture over the season at", sel, format_func=lambda p: label_of[p], key="rain_plant")
    cal = data["calendar"][data["calendar"]["in_season"]]
    ep = e[e["plant_id"] == pick]
    fig = go.Figure(go.Bar(x=cal["date"], y=cal["rain_mm"], name="Rain, mm", marker_color="#90CDF4"))
    fig.add_trace(go.Scatter(x=ep["date"], y=ep["aggregate_moisture_pct"], yaxis="y2", name="Aggregate moisture, %",
                             mode="lines", line=dict(color=color_of[pick], width=2)))
    fig.update_layout(title=f"{label_of[pick]}: rain and aggregate moisture", yaxis_title="Rain, mm",
                      yaxis2=dict(overlaying="y", side="right", title="Moisture, %", showgrid=False))
    st.plotly_chart(_sf(fig, 300), **_PL_KW)

    st.subheader("Cost per tonne")
    cpt = A.cost_per_tonne(t)
    k1, k2 = st.columns([1.2, 1])
    fig = go.Figure()
    cat_colors = dict(zip(COST_CATEGORIES, ["#1F3A5F", "#2B6CB0", "#90CDF4", "#2C7A7B", "#B7791F"], strict=True))
    for cat in [c for c in COST_CATEGORIES if c in cpt.columns]:
        fig.add_trace(go.Bar(x=cpt["plant_id"].map(label_of), y=cpt[cat], name=cat, marker_color=cat_colors[cat],
                             hovertemplate="%{x}<br>" + cat + " $%{y:.2f}/t<extra></extra>"))
    fig.add_trace(go.Scatter(x=cpt["plant_id"].map(label_of), y=cpt["Total"], mode="text", text=[f"${v:.2f}" for v in cpt["Total"]],
                             textposition="top center", showlegend=False))
    fig.update_layout(barmode="stack", title="Cost per tonne by category, CAD", yaxis_title="CAD per tonne")
    k1.plotly_chart(_sf(fig, 380), **_PL_KW)
    k2.dataframe(cpt.assign(plant=cpt["plant_id"].map(label_of)).set_index("plant").drop(columns=["plant_id"]).round(2), **_DF_KW)
    k2.caption("Binder and aggregates are most of the cost, so a small binder overuse costs more than a large fuel saving.")

# ============================================================== QUALITY
with tabs[3]:
    q = A.quality(t)
    qs = A.qc_summary(t)
    st.dataframe(qs.drop(columns=["plant_id"]).rename(columns={
        "pass_rate": "pass rate %", "binder_dev_avg": "binder vs design, pts", "binder_out": "binder out %",
        "voids_avg": "air voids avg %", "voids_out": "voids out %", "p475_out": "4.75 mm out %", "p0075_out": "0.075 mm out %"}).round(2),
        hide_index=True, **_DF_KW)
    a1, a2, a3 = st.columns(3)
    qp = a1.selectbox("Plant", sel, format_func=lambda p: label_of[p], index=sel.index("P03") if "P03" in sel else 0)
    mixes = list(data["mix_designs"]["mix_id"])
    qm = a2.selectbox("Mix", mixes, format_func=lambda m: f"{m} {data['mix_designs'].set_index('mix_id').loc[m, 'mix_name']}")
    metric = a3.selectbox("Property", list(A.QC_METRICS), format_func=lambda m: A.QC_METRICS[m][0])
    g, lim = A.control_chart(q, qp, qm, metric)
    if g.empty:
        st.info("No tests for this plant and mix.")
    else:
        fig = go.Figure(go.Scatter(x=g["sample_time"], y=g[metric], mode="lines+markers", name="Test result",
                                   line=dict(color=ui.NAVY, width=1), marker=dict(size=6, color=np.where(g["out_of_spec"], ui.RED, ui.NAVY))))
        for y, name, color, dash in ((lim["usl"], "Spec limit", ui.RED, "solid"), (lim["lsl"], "Spec limit", ui.RED, "solid"),
                                     (lim["ucl"], "Control limit", ui.AMBER, "dash"), (lim["lcl"], "Control limit", ui.AMBER, "dash"),
                                     (lim["target"], "Design target", ui.GREEN, "dot"), (lim["mean"], "Average", ui.INK2, "dashdot")):
            fig.add_hline(y=y, line=dict(color=color, dash=dash, width=1.4), annotation_text=f"{name} {y:.2f}", annotation_position="right")
        fig.update_layout(title=f"{label_of[qp]} · {qm} · {A.QC_METRICS[metric][0]} (individuals chart)", yaxis_title=A.QC_METRICS[metric][0])
        _sf(fig, 400).update_layout(margin=dict(r=150))
        st.plotly_chart(fig, **_PL_KW)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Average vs target", f"{lim['mean']:.2f}", f"{lim['mean'] - lim['target']:+.2f}", delta_color="off")
        m2.metric("Out of spec", f"{g['out_of_spec'].sum()} of {len(g)}")
        m3.metric("Out of control", f"{g['out_of_control'].sum()}")
        m4.metric("Cpk", f"{lim['cpk']:.2f}")
        st.caption("Control limits = average ± 2.66 × average moving range. Spec limits come from the mix design. "
                   "A centred process with Cpk ≥ 1.33 rarely produces out-of-spec mix.")
    fig = go.Figure()
    for pid, gg in q.groupby("plant_id"):
        fig.add_trace(go.Box(y=gg["binder_dev"], name=label_of[pid], marker_color=color_of[pid], boxmean=True))
    fig.add_hline(y=0, line=dict(color=ui.GREEN, dash="dot"))
    fig.update_layout(title="Binder content minus mix design, percentage points (all mixes)", showlegend=False)
    st.plotly_chart(_sf(fig, 320), **_PL_KW)

# ============================================================== LOAD-OUT
with tabs[4]:
    k = A.loadouts(t)
    wh = A.wait_by_hour(t)
    l1, l2 = st.columns(2)
    fig = go.Figure()
    for pid, g in wh.groupby("plant_id"):
        fig.add_trace(go.Scatter(x=g["arrival_hour"], y=g["avg_wait_min"], mode="lines+markers", name=label_of[pid], line=dict(color=color_of[pid])))
    fig.update_layout(title="Average wait by arrival hour, minutes", xaxis_title="Arrival hour", yaxis_title="Minutes")
    l1.plotly_chart(_sf(fig, 340), **_PL_KW)
    fig = go.Figure()
    for pid, g in wh.groupby("plant_id"):
        fig.add_trace(go.Bar(x=g["arrival_hour"], y=g["loads"] / max(1, k[k.plant_id == pid]["date"].nunique()), name=label_of[pid],
                             marker_color=color_of[pid]))
    fig.update_layout(title="Trucks arriving per hour, average day", xaxis_title="Arrival hour", yaxis_title="Trucks", barmode="group")
    l2.plotly_chart(_sf(fig, 340), **_PL_KW)
    lanes = data["plants"].set_index("plant_id")["loadout_lanes"]
    summ = k.groupby("plant_id").agg(loads=("wait_min", "size"), avg_wait=("wait_min", "mean"), p90_wait=("wait_min", lambda s: s.quantile(0.9)),
                                     over_20_pct=("wait_min", lambda s: 100 * (s > 20).mean()), avg_load_min=("load_min", "mean")).reset_index()
    summ.insert(1, "lanes", summ["plant_id"].map(lanes))
    summ["plant_id"] = summ["plant_id"].map(label_of)
    st.dataframe(summ.round(1), hide_index=True, **_DF_KW)

# ============================================================== FINDINGS
with tabs[5]:
    fs = A.findings(t)
    if not fs:
        st.info("No findings above the thresholds for the selected plants.")
    else:
        st.metric("Opportunity found, per season", A.fmt_money(sum(f.value_cad for f in fs)), f"{len(fs)} findings", delta_color="off")
        fig = go.Figure(go.Bar(y=[f"{f.plant}: {f.title}" for f in fs][::-1], x=[f.value_cad for f in fs][::-1], orientation="h",
                               marker_color=ui.NAVY, text=[A.fmt_money(f.value_cad) for f in fs][::-1], textposition="outside"))
        fig.update_layout(title="Value per season, CAD", xaxis_title="CAD")
        st.plotly_chart(_sf(fig, 90 + 60 * len(fs)), **_PL_KW)
        for i, f in enumerate(fs, start=1):
            with st.container(border=True):
                h1, h2 = st.columns([4, 1])
                h1.markdown(f"#### {i}. {f.title}\n**{f.plant}** · owner: {f.owner}")
                h2.metric("per season", A.fmt_money(f.value_cad))
                st.markdown("\n".join(f"- {x}" for x in f.evidence))
                st.markdown(f"**Recommended action.** {f.action}")
                st.caption(f"How valued: {f.basis}")
        b1, b2 = st.columns(2)
        b1.download_button("One-page findings PDF", findings_pdf(t), "plant_findings.pdf", "application/pdf", **_BT_KW)
        b2.download_button("Findings (CSV)", findings_csv(t), "plant_findings.csv", "text/csv", **_BT_KW)

# ============================================================== DATA CHECK
with tabs[6]:
    e_cnt = sum(i.severity == "error" for i in issues)
    w_cnt = len(issues) - e_cnt
    d1, d2, d3 = st.columns(3)
    d1.metric("Errors", e_cnt)
    d2.metric("Warnings", w_cnt)
    d3.metric("Rows checked", f"{sum(len(df) for df in data.values()):,}")
    if not issues:
        st.success("No problems found.")
    for iss in issues:
        (st.error if iss.severity == "error" else st.warning)(f"**{iss.table}**: {iss.message}")
    st.dataframe(pd.DataFrame([{"table": n, "rows": len(data[n]), "columns": len(data[n].columns),
                                "rows with errors": int(problem_rows(data, n).sum())} for n in SCHEMA]), hide_index=True, **_DF_KW)
    st.caption("Errors make a number wrong and are left out of the analysis until corrected. Warnings are worth a look. "
               "Checks: missing or duplicate keys, references to unknown plants, equipment or mixes, run hours above "
               "scheduled hours, negative minutes, impossible lab values, ticket times out of order.")

# ============================================================== FIX DATA
with tabs[7]:
    st.caption("Pick a table, correct cells, add rows (last line) or delete rows, then **Apply**. Fixes last for this session: "
               "download the corrected workbook and use it as your source next time.")
    by_table: dict[str, list] = {}
    for iss in issues:
        by_table.setdefault(iss.table, []).append(iss)

    def _label(name: str) -> str:
        found = by_table.get(name, [])
        e_ = sum(i.severity == "error" for i in found)
        w_ = len(found) - e_
        mark = " ✏️" if name in st.session_state["fixes"] else ""
        return f"{name}{mark}" + (f"  ·  {e_} error(s)" if e_ else "") + (f"  ·  {w_} warning(s)" if w_ else "")

    tables = fixable_tables()
    first_bad = next((n for n in tables if any(i.severity == "error" for i in by_table.get(n, []))), tables[0])
    f1, f2 = st.columns([1.3, 2.0])
    pick_t = f1.selectbox("Table", tables, index=tables.index(first_bad), format_func=_label, key="fix_table")
    only_bad = f1.toggle("Only rows with problems", value=True, key="fix_only_bad")
    with f2:
        found = by_table.get(pick_t, [])
        if found:
            for iss in found:
                (st.error if iss.severity == "error" else st.warning)(iss.message)
        else:
            st.success(f"No problems found in {pick_t}.")
    nonce = st.session_state.get("fix_nonce", 0)
    frame = table_frame(data, pick_t)
    mask = problem_rows(data, pick_t)
    view = frame[mask] if only_bad else frame
    plants_l = sorted(data["plants"]["plant_id"])
    pick_opts = {
        "plant_id": plants_l, "equipment_id": sorted(data["equipment"]["equipment_id"]), "mix_id": sorted(data["mix_designs"]["mix_id"]),
        "category": list(DOWNTIME_CATEGORIES), "cost_category": list(COST_CATEGORIES),
    }
    cfg = {}
    for c in view.columns:
        if c in pick_opts and not (pick_t == "plants" and c == "plant_id") and not (pick_t == "equipment" and c == "equipment_id") \
                and not (pick_t == "mix_designs" and c == "mix_id"):
            cfg[c] = st.column_config.SelectboxColumn(c, options=pick_opts[c])
        elif pd.api.types.is_datetime64_any_dtype(view[c]):
            has_time = SCHEMA.get(pick_t) and dict((n, ty) for n, ty, *_ in SCHEMA[pick_t]).get(c) == "datetime"
            cfg[c] = (st.column_config.DatetimeColumn(c, format="YYYY-MM-DD HH:mm") if has_time
                      else st.column_config.DateColumn(c, format="YYYY-MM-DD"))
    if only_bad and view.empty:
        st.info("No rows with errors in this table. Switch off **Only rows with problems** to edit any row.")
    edited = st.data_editor(view, column_config=cfg, num_rows="fixed" if only_bad else "dynamic", hide_index=not only_bad,
                            key=f"fix_editor_{pick_t}_{only_bad}_{nonce}", **_DF_KW)
    if only_bad:
        st.caption("Row numbers match the full table. Correct the values, then Apply. To delete rows, switch off the filter.")
    b1, b2, b3, b4 = st.columns(4)
    if b1.button("Apply changes", type="primary", **_BT_KW):
        if only_bad:
            full = frame.copy()
            full.loc[edited.index, edited.columns] = edited
        else:
            full = edited
        st.session_state["fixes"][pick_t] = full
        st.session_state["fix_nonce"] = nonce + 1
        st.rerun()
    if b2.button("Undo this table", disabled=pick_t not in st.session_state["fixes"], **_BT_KW):
        st.session_state["fixes"].pop(pick_t, None)
        st.session_state["fix_nonce"] = nonce + 1
        st.rerun()
    if b3.button("Undo all fixes", disabled=not st.session_state["fixes"], **_BT_KW):
        st.session_state["fixes"] = {}
        st.session_state["fix_nonce"] = nonce + 1
        st.rerun()
    b4.download_button("Download corrected workbook", workbook_bytes(data), "plant_data_corrected.xlsx", mime=XLSX, key="dl_fixed", **_BT_KW)

# ============================================================== EXPORT
with tabs[8]:
    st.subheader("Exports")
    st.caption("All exports use the plants selected in the sidebar and any fixes made in Fix data.")
    x1, x2 = st.columns(2)
    with x1:
        st.markdown("**Excel analysis workbook**  \nKPI sheet with live SUMIFS formulas, Pareto, MTBF/MTTR, cost per tonne, quality, "
                    "truck waits, findings, and the data as Excel tables ready for pivot tables.")
        if st.button("Build Excel workbook", key="mk_xlsx"):
            st.session_state["xlsx"] = excel_report(t)
        if "xlsx" in st.session_state:
            st.download_button("Download Excel workbook", st.session_state["xlsx"], "plant_performance_analysis.xlsx", mime=XLSX, **_BT_KW)
        st.markdown("**One-page findings PDF**  \nThe three largest opportunities with evidence, $ and action, for a plant manager.")
        st.download_button("Download findings PDF", findings_pdf(t), "plant_findings.pdf", "application/pdf", key="pdf2", **_BT_KW)
    with x2:
        st.markdown("**Power BI**  \nStar schema as CSV files (facts: production, downtime, quality, cost, load-out; dimensions: plant, "
                    "date, equipment, mix) and a Power BI Project (.pbip) with relationships and DAX measures. Unzip, set the "
                    "DataFolder parameter to the unzipped data folder, and open the .pbip in Power BI Desktop.")
        folder = st.text_input("DataFolder for the Power BI model", r"D:\Project\plant-performance-analyst\powerbi\data")
        if st.button("Build Power BI package", key="mk_pbi"):
            with tempfile.TemporaryDirectory() as tmp:
                write_powerbi(t, tmp, data_folder=folder)
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                    for f in Path(tmp).rglob("*"):
                        if f.is_file():
                            z.write(f, Path("powerbi") / f.relative_to(tmp))
                st.session_state["pbi"] = buf.getvalue()
        if "pbi" in st.session_state:
            st.download_button("Download Power BI package (.zip)", st.session_state["pbi"], "plant_performance_powerbi.zip", "application/zip", **_BT_KW)
        st.markdown("**Input data**  \nThe whole dataset as one workbook, a sheet per table, including any fixes.")
        st.download_button("Download input workbook", workbook_bytes(data), "plant_data.xlsx", mime=XLSX, key="dl_in", **_BT_KW)
