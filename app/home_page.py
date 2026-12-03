"""Home: the plant manager's one-minute view.

The six season KPIs first, tinted by status. Then five cards in sidebar order, one per objective group: the headline
KPI, a small chart of its trend, a green / amber / red status and up to three open alerts, each linking to the page
that fixes it with the right filter already set; the sixth slot lists the worst alert of every group. A dismissible
panel explains how the app is organized.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field

import navigation as nav
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import ui_common as ui

from plant_analyst import analysis as A

STATUS_COLOR = {"Green": ui.GREEN, "Amber": ui.AMBER, "Red": ui.RED, "Not set up": ui.NEUTRAL}
SEVERITY = {"Red": "Critical", "Amber": "Warning"}
SHORT = {"Tonnes per run hour": "throughput", "Uptime": "uptime", "Fuel per tonne": "gas per tonne",
         "Cost per tonne": "cost per tonne", "QC pass rate": "QC pass rate", "Truck wait at load-out": "truck wait"}
KPI_FMT = {"Tonnes per run hour": "{:.0f} t/h", "Uptime": "{:.1f}%", "Fuel per tonne": "{:.2f} m³/t",
           "Cost per tonne": "${:.2f}/t", "QC pass rate": "{:.1f}%", "Truck wait at load-out": "{:.1f} min"}


@dataclass
class Alert:
    text: str
    page: str
    state: dict = field(default_factory=dict)
    severity: str = "Warning"   # Critical / Warning / Info


@dataclass
class Card:
    group: str
    kpi: str
    kpi_label: str
    trend: str
    status: str
    alerts: list[Alert]
    chart: go.Figure | None = None
    chart_title: str = ""


_PL_KW = {"width": "stretch"} if "width" in inspect.signature(st.plotly_chart).parameters else {"use_container_width": True}
_BT_KW = {"width": "stretch"} if "width" in inspect.signature(st.button).parameters else {"use_container_width": True}
_CHART_KW = {"config": {"displayModeBar": False, "staticPlot": True}}


def _spark(fig: go.Figure, height: int = 118, **kw) -> go.Figure:
    """A small chart for a card: no legend, little margin, light axes."""
    ui.style_fig(fig, height, showlegend=False, **kw)
    fig.update_layout(margin=dict(l=4, r=6, t=6, b=4), font=dict(size=10), bargap=0.25)
    fig.update_xaxes(showgrid=False, tickfont=dict(size=9))
    fig.update_yaxes(tickfont=dict(size=9), nticks=4)
    return fig


def _line_chart(x, y, color: str, target: float | None = None, suffix: str = "%", fmt: str = ".1f") -> go.Figure:
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines+markers", line=dict(color=color, width=2.2), marker=dict(size=4),
                               hovertemplate="%{x}: %{y:" + fmt + "}" + suffix + "<extra></extra>"))
    if target is not None:
        fig.add_hline(y=target, line=dict(color=ui.INK2, width=1, dash="dot"))
    return _spark(fig)


def _bar_chart(x, y, colors, horizontal: bool = False, text=None) -> go.Figure:
    b = (go.Bar(y=x, x=y, orientation="h", marker_color=colors, text=text if text is not None else y, textposition="auto")
         if horizontal else go.Bar(x=x, y=y, marker_color=colors, text=text, textposition="auto"))
    fig = _spark(go.Figure(b))
    if horizontal:
        fig.update_layout(height=34 + 24 * len(x))
        fig.update_yaxes(autorange="reversed", tickmode="array", tickvals=list(x), tickfont=dict(size=10))
        fig.update_xaxes(visible=False)
    return fig


def _worst(statuses: list[str]) -> str:
    return "Red" if "Red" in statuses else ("Amber" if "Amber" in statuses else "Green")


def _trend(cur: float, prev: float, unit: str, what: str, fmt: str = "+.1f") -> str:
    d = cur - prev
    return f"{'▲' if d >= 0 else '▼'} {d:{fmt}} {unit} {what}"


def _kpi_alerts(kp: pd.DataFrame, kpis: tuple[str, ...], page: str, state_key: str | None = None) -> list[Alert]:
    """One alert per plant and KPI off target, red first, then by size of the gap."""
    rows = []
    for _, r in kp[kp["plant_id"] != "ALL"].iterrows():
        for k in kpis:
            s, v, tg = r[f"{k} status"], r[k], r[f"{k} target"]
            if s not in SEVERITY:
                continue
            gap = abs(v - tg) / abs(tg) if tg else 0
            text = f"{r['plant_id']} {SHORT[k]} {KPI_FMT[k].format(v)} vs target {KPI_FMT[k].format(tg)}"
            rows.append((0 if s == "Red" else 1, -gap, Alert(text, page, {state_key: r["plant_id"]} if state_key else {},
                                                             SEVERITY[s])))
    return [a for *_, a in sorted(rows, key=lambda x: (x[0], x[1]))]


# --------------------------------------------------------------------------- one builder per group
def _perf(t, kp) -> Card:
    tot = kp.iloc[-1]
    ks = [k for k in KPI_FMT if tot[f"{k} status"]]
    st_ = [tot[f"{k} status"] for k in ks]
    on = sum(s == "Green" for s in st_)
    mk = A.monthly_kpis(t)
    chart, trend = None, ""
    if len(mk):
        m = mk.groupby("month").apply(lambda g: (g["Uptime"] * g["Tonnes"]).sum() / g["Tonnes"].sum(), include_groups=False)
        if len(m) > 1:
            trend = _trend(m.iloc[-1], m.iloc[-2], "pts", f"uptime in {m.index[-1]:%b} vs {m.index[-2]:%b}")
            chart = _line_chart(pd.to_datetime(m.index).strftime("%b"), m.values, nav.GROUP["perf"].color,
                                target=tot["Uptime target"] if pd.notna(tot["Uptime target"]) else None)
    alerts = _kpi_alerts(kp, ("Uptime", "Tonnes per run hour", "Cost per tonne"), "compare")
    return Card("perf", f"{on} of {len(ks)}", "season KPIs on target, all selected plants", trend, _worst(st_), alerts[:3],
                chart, "Uptime by month, % (dotted = target)")


def _rel(t, kp) -> Card:
    d = A.downtime(t)
    f = d[d["is_failure"]]
    hours = f["minutes"].sum() / 60
    rep = A.repeat_offenders(t)
    rep_status = "" if rep.empty else ("Red" if (rep["major_repairs"] >= 4).any() else "Amber")
    status = _worst([s for s in (kp.iloc[-1]["Uptime status"], rep_status) if s])
    wk = f.groupby("week")["minutes"].sum().div(60).sort_index()
    trend, chart = "", None
    if len(wk) > 1:
        trend = _trend(wk.iloc[-1], wk.iloc[-2], "h", "in the last week vs the week before", "+.0f")
        w = wk.tail(10)
        chart = _bar_chart(pd.to_datetime(w.index).strftime("%d %b"), w.values.round(0), nav.GROUP["rel"].color)
    alerts = []
    for r in rep.head(2).itertuples():
        alerts.append(Alert(f"{r.equipment_id} {r.equipment_name}: {r.major_repairs} major repairs, still failing", "repeats",
                            {"rep_eq": r.equipment_id}, "Critical" if r.major_repairs >= 4 else "Warning"))
    if len(f):
        top = A.pareto(f, "reason").iloc[0]
        alerts.append(Alert(f"Top cause: {top['reason']}, {top['hours']:.0f} h ({100 * top['minutes'] / f['minutes'].sum():.0f}%)",
                            "pareto", severity="Info"))
    return Card("rel", f"{hours:,.0f} h", f"equipment downtime, {len(f):,} stops this season", trend, status, alerts[:3],
                chart, "Equipment downtime by week, hours")


def _energy(t, kp) -> Card:
    tot = kp.iloc[-1]
    status = _worst([s for s in (tot["Cost per tonne status"], tot["Fuel per tonne status"]) if s])
    p = A.production(t)
    m = p.groupby("month").agg(fuel=("fuel_m3", "sum"), t=("tonnes_produced", "sum"))
    m = (m["fuel"] / m["t"]).dropna()
    trend, chart = "", None
    if len(m) > 1:
        trend = _trend(m.iloc[-1], m.iloc[-2], "m³/t", f"gas in {m.index[-1]:%b} vs {m.index[-2]:%b}", "+.2f")
        chart = _line_chart(pd.to_datetime(m.index).strftime("%b"), m.values, nav.GROUP["energy"].color,
                            target=tot["Fuel per tonne target"] if pd.notna(tot["Fuel per tonne target"]) else None,
                            suffix=" m³/t", fmt=".2f")
    alerts = (_kpi_alerts(kp, ("Fuel per tonne",), "fuel", "rain_plant") + _kpi_alerts(kp, ("Cost per tonne",), "cost"))
    alerts.sort(key=lambda a: a.severity != "Critical")
    return Card("energy", KPI_FMT["Cost per tonne"].format(tot["Cost per tonne"]),
                f"cost per tonne · gas {KPI_FMT['Fuel per tonne'].format(tot['Fuel per tonne'])}", trend, status,
                alerts[:3], chart, "Gas per tonne by month, m³/t (dotted = target)")


def _quality(t, kp) -> Card:
    tot = kp.iloc[-1]
    status = _worst([s for s in (tot["QC pass rate status"], tot["Truck wait at load-out status"]) if s])
    q = A.quality(t)
    m = q.groupby("month")["passed"].mean().mul(100)
    trend, chart = "", None
    if len(m) > 1:
        trend = _trend(m.iloc[-1], m.iloc[-2], "pts", f"pass rate in {m.index[-1]:%b} vs {m.index[-2]:%b}")
        chart = _line_chart(pd.to_datetime(m.index).strftime("%b"), m.values, nav.GROUP["quality"].color,
                            target=tot["QC pass rate target"] if pd.notna(tot["QC pass rate target"]) else None)
    alerts = _kpi_alerts(kp, ("QC pass rate",), "control", "q_plant") + _kpi_alerts(kp, ("Truck wait at load-out",), "trucks")
    alerts.sort(key=lambda a: a.severity != "Critical")
    return Card("quality", KPI_FMT["QC pass rate"].format(tot["QC pass rate"]),
                f"QC pass rate · truck wait {KPI_FMT['Truck wait at load-out'].format(tot['Truck wait at load-out'])}",
                trend, status, alerts[:3], chart, "QC pass rate by month, % (dotted = target)")


def _findings(t, log: pd.DataFrame) -> Card:
    fs = A.findings(t)
    if not fs:
        return Card("findings", "$0", "no findings above the thresholds", "", "Green", [])
    total = sum(f.value_cad for f in fs)
    open_ = log[~log["status"].isin(["Done", "Verified"])] if len(log) else log
    unowned = open_[open_["owner"].fillna("").astype(str).str.strip() == ""] if len(open_) else open_
    status = "Green" if len(open_) == 0 else ("Red" if len(unowned) else "Amber")
    alerts = []
    if len(unowned):
        alerts.append(Alert(f"{len(unowned)} corrective action(s) without an owner", "actions", severity="Critical"))
    alerts += [Alert(f"{f.plant}: {f.title} ({A.fmt_money(f.value_cad)} a season)", "findings", severity="Info")
               for f in fs[:3 - len(alerts)]]
    top = fs[:4]
    chart = _bar_chart([f"{f.plant_id} {f.key}"[:22] for f in top], [round(f.value_cad / 1000) for f in top],
                       nav.GROUP["findings"].color, horizontal=True, text=[A.fmt_money(f.value_cad) for f in top])
    return Card("findings", A.fmt_money(total), f"opportunity per season from {len(fs)} costed findings",
                f"{len(open_)} of {len(log)} corrective actions still open", status, alerts, chart,
                "Value of the largest findings, CAD a season")


# --------------------------------------------------------------------------- drawing
def _alert_button(a: Alert, key: str) -> None:
    icon = ui.SEVERITY_ICON.get(a.severity, "🔵")
    with st.container(key=f"paalert_{a.severity}_{key}"):
        if st.button(f"{icon} {a.text}", key=key, help=f"Open {nav.PAGE[a.page].title}", type="tertiary", **_BT_KW):
            nav.go(a.page, **a.state)


def _draw(card: Card, pages: dict) -> None:
    g = nav.GROUP[card.group]
    color = STATUS_COLOR[card.status]
    with st.container(border=True):
        st.markdown(
            f"<div class='pa-card' style='border-top-color:{g.color}'>"
            f"<span class='pa-badge' style='background:{color}'>{card.status}</span>"
            f"<div class='t' style='color:{g.color}'>{g.title}</div><div class='q'>{g.question}</div>"
            f"<div class='k' style='color:{color if card.status in ('Red', 'Amber') else ui.INK}'>{card.kpi}</div>"
            f"<div class='kl'>{card.kpi_label}</div>"
            f"<div class='tr'>{card.trend or '&nbsp;'}</div></div>",
            unsafe_allow_html=True,
        )
        if card.chart is not None:
            st.caption(card.chart_title)
            st.plotly_chart(card.chart, key=f"home_chart_{card.group}", **_PL_KW, **_CHART_KW)
        for i, a in enumerate(card.alerts):
            _alert_button(a, f"home_{card.group}_{i}")
        if not card.alerts and card.status != "Not set up":
            st.caption("✓ Nothing open")
        first = nav.pages_in(card.group)[0]
        st.page_link(pages[first.key], label=f"Open {g.title.split('· ')[-1]}", icon=":material/arrow_forward:")


def _top_alerts(cards: list[Card]) -> None:
    """The last slot: the worst alert of each group, worst first."""
    with st.container(border=True):
        st.markdown(f"<div class='pa-card' style='border-top-color:{ui.RED}'><div class='t' style='color:{ui.RED}'>"
                    "Top alerts today</div><div class='q'>The most urgent item of each group, worst first.</div></div>",
                    unsafe_allow_html=True)
        rank = {"Critical": 0, "Warning": 1, "Info": 2}
        top = sorted(((min(rank.get(a.severity, 2) for a in c.alerts), i, c) for i, c in enumerate(cards) if c.alerts),
                     key=lambda x: (x[0], x[1]))
        if not top:
            st.caption("✓ Nothing open in any group")
        for _, _, c in top:
            a = min(c.alerts, key=lambda x: rank.get(x.severity, 2))
            st.markdown(f"<span class='pa-chip' style='background:{nav.GROUP[c.group].color};font-size:.68rem'>"
                        f"{nav.GROUP[c.group].title}</span>", unsafe_allow_html=True)
            _alert_button(a, f"home_top_{c.group}")


def _glance(kp: pd.DataFrame) -> None:
    """The six season KPIs for the selected plants, each tile tinted by its status against target."""
    tot = kp.iloc[-1]
    cols = st.columns(len(KPI_FMT))
    for i, (c, (k, f)) in enumerate(zip(cols, KPI_FMT.items(), strict=True)):
        tg, s = tot[f"{k} target"], tot[f"{k} status"] or "Info"
        delta = None
        if tg is not None and pd.notna(tg) and pd.notna(tot[k]):
            delta = f"{tot[k] - tg:+.2f} vs target" if k == "Fuel per tonne" else f"{tot[k] - tg:+.1f} vs target"
        with c, st.container(key=f"glance_{s}_{i}"):
            st.metric(k, f.format(tot[k]), delta, delta_color="inverse" if A.KPI_BETTER[k] == "Lower" else "normal")


def render(*, t, kp: pd.DataFrame, log: pd.DataFrame, pages: dict, n_err: int) -> None:
    ss = st.session_state
    if not ss.get("home_guide_hidden"):
        with st.container(border=True):
            c1, c2 = st.columns([12, 1.4])
            c1.markdown("**How this app is organized.** The sidebar follows an analyst's week: check the scorecard, find "
                        "what stops the plants, explain gas and cost, keep the mix in spec and the trucks moving, then put "
                        "a dollar value on it and follow the actions. Each group answers one question:")
            if c2.button("Got it", key="home_guide_hide"):
                ss["home_guide_hidden"] = True
                st.rerun()
            cols = st.columns(3)
            for i, g in enumerate(nav.GROUPS):
                cols[i % 3].markdown(f"**{g.title}**  \n<span style='font-size:.85rem;color:{ui.INK2}'>{g.question}</span>",
                                     unsafe_allow_html=True)
            st.caption("Data source and plants sit in the bar at the top and apply to every page. Every alert opens the "
                       "page that explains it, and every page ends with links to the pages you usually open next.")

    nav.section("Season at a glance")
    _glance(kp)
    if n_err:
        st.caption(f"⚠️ {n_err} data error(s): the rows involved are left out until corrected in **Settings & Data**.")
    nav.section("The five areas")
    cards = [_perf(t, kp), _rel(t, kp), _energy(t, kp), _quality(t, kp), _findings(t, log)]
    for row in (cards[:3], cards[3:]):
        cols = st.columns(3)
        for col, card in zip(cols, row, strict=False):
            with col:
                _draw(card, pages)
        if len(row) == 2:
            with cols[2]:
                _top_alerts(cards)
    if not ss.get("home_guide_hidden"):
        return
    with st.expander("Show the guide again"):
        if st.button("Show the guide", key="home_guide_show"):
            ss["home_guide_hidden"] = False
            st.rerun()
