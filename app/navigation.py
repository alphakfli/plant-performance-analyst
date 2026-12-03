"""Navigation by objective: five groups, each answering one question a plant manager asks, plus Settings & Data.

The sidebar reads like an analyst's week: check the scorecard, find what stops the plants, explain gas and cost, keep
the mix in spec and the trucks moving, then put a dollar value on it and follow the actions. Every page belongs to
exactly one group. Pages are registered here (key, title, group, icon, URL) and the app binds each key to the function
that draws it; the sidebar, the page header and the "Related" line all come from this registry, so a page added here
shows up everywhere at once. Same pattern and palette as ShopFloor Planner (see its UI and UX design guide).
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

APP_TITLE = "Plant Performance Analyst"


@dataclass(frozen=True)
class Group:
    key: str
    title: str
    question: str
    icon: str
    color: str = "#4A5568"   # the group's colour: sidebar heading, page buttons, Home card stripe


@dataclass(frozen=True)
class PageDef:
    key: str
    title: str
    group: str        # Group.key, or "" for Home
    icon: str
    url: str
    replaces: str = ""   # the tab (and section) it came from


GROUPS: tuple[Group, ...] = (
    Group("perf", "1 · Performance", "Are the plants hitting their targets?", ":material/speed:", "#1F4E79"),
    Group("rel", "2 · Reliability", "What stops the plants, and is the fix holding?", ":material/build:", "#2D6A73"),
    Group("energy", "3 · Energy & Cost", "What drives gas use and cost per tonne?", ":material/local_fire_department:",
          "#7A6648"),
    Group("quality", "4 · Quality & Service", "Is the mix in spec, and are trucks loaded fast?", ":material/verified:",
          "#5E5A7A"),
    Group("findings", "5 · Findings & Actions", "Where is the money, and who is acting on it?", ":material/savings:",
          "#3B6B5C"),
    Group("settings", "Settings & Data", "Data checks, fixes and exports.", ":material/settings:", "#4A5568"),
)
GROUP = {g.key: g for g in GROUPS}

PAGES: tuple[PageDef, ...] = (
    PageDef("home", "Home", "", ":material/home:", "home", "(new)"),
    # 1 Performance
    PageDef("scorecard", "Check the scorecard", "perf", ":material/scoreboard:", "scorecard", "Overview › Scorecard"),
    PageDef("compare", "Compare plants", "perf", ":material/compare_arrows:", "compare-plants", "Overview › Plant vs plant"),
    PageDef("trend", "Follow the monthly trend", "perf", ":material/show_chart:", "monthly-trend", "Overview › Monthly trend"),
    # 2 Reliability
    PageDef("pareto", "Rank downtime causes", "rel", ":material/bar_chart:", "downtime-pareto", "Downtime › Pareto"),
    PageDef("reliability", "Check equipment reliability", "rel", ":material/precision_manufacturing:", "mtbf-mttr",
            "Downtime › MTBF and MTTR"),
    PageDef("repeats", "Track repeat failures", "rel", ":material/autorenew:", "repeat-failures",
            "Downtime › Repeat failures + Root-cause notes"),
    # 3 Energy & Cost
    PageDef("fuel", "Explain gas per tonne", "energy", ":material/water_drop:", "gas-per-tonne",
            "Energy and cost › Fuel vs moisture"),
    PageDef("cost", "Break down cost per tonne", "energy", ":material/payments:", "cost-per-tonne",
            "Energy and cost › Cost per tonne"),
    # 4 Quality & Service
    PageDef("qc", "Review QC results", "quality", ":material/science:", "qc-results", "Quality › Summary"),
    PageDef("control", "Read control charts", "quality", ":material/ssid_chart:", "control-charts", "Quality › Control chart"),
    PageDef("trucks", "Cut truck waits", "quality", ":material/local_shipping:", "truck-waits", "Load-out"),
    # 5 Findings & Actions
    PageDef("findings", "Review costed findings", "findings", ":material/lightbulb:", "findings", "Findings"),
    PageDef("actions", "Track corrective actions", "findings", ":material/checklist:", "corrective-actions",
            "Downtime › Corrective action log"),
    # Settings & Data
    PageDef("data_check", "Check the data", "settings", ":material/fact_check:", "data-check", "Data check"),
    PageDef("fix_data", "Fix data", "settings", ":material/rule:", "fix-data", "Fix data"),
    PageDef("export", "Export", "settings", ":material/download:", "export", "Export"),
)
PAGE = {p.key: p for p in PAGES}

# The two or three pages a user usually opens next, so the groups read as one connected flow
RELATED: dict[str, tuple[str, ...]] = {
    "home": ("scorecard", "pareto", "findings"),
    "scorecard": ("compare", "trend", "findings"),
    "compare": ("scorecard", "pareto", "cost"),
    "trend": ("scorecard", "fuel", "control"),
    "pareto": ("reliability", "repeats", "actions"),
    "reliability": ("repeats", "pareto", "actions"),
    "repeats": ("actions", "reliability", "findings"),
    "fuel": ("cost", "trend", "findings"),
    "cost": ("fuel", "qc", "findings"),
    "qc": ("control", "cost", "findings"),
    "control": ("qc", "actions"),
    "trucks": ("findings", "actions", "compare"),
    "findings": ("actions", "export", "scorecard"),
    "actions": ("findings", "repeats", "export"),
    "data_check": ("fix_data", "export"),
    "fix_data": ("data_check", "export"),
    "export": ("findings", "fix_data"),
}

GOTO = "_nav_goto"      # session key: a page key to open on the next run (Home links, tests)
PENDING = "_nav_state"  # session key: filters to set before any widget is drawn on the next run


def pages_in(group: str) -> list[PageDef]:
    return [p for p in PAGES if p.group == group]


def go(key: str, **state) -> None:
    """Open page ``key`` on the next run, with ``state`` set first (the filters the target page should start with).

    The state is applied at the top of the next run, before any widget exists, because a widget's value cannot be
    changed once the widget has been drawn in the current run.
    """
    st.session_state[PENDING] = state
    st.session_state[GOTO] = key
    st.rerun()


def apply_pending() -> None:
    st.session_state.update(st.session_state.pop(PENDING, {}))


def tint(color: str, alpha: float) -> str:
    """``color`` (#RRGGBB) mixed with white: a light background in the same hue."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02X}{:02X}{:02X}".format(*(round(255 - (255 - c) * alpha) for c in (r, g, b)))


def sidebar_nav(pages: dict, current: str) -> None:
    """Home, then one coloured, collapsible heading per group; the current group is open and the current page marked."""
    cur_group = PAGE[current].group if current in PAGE else ""
    st.markdown(f"<div class='pa-brand'>🏭 {APP_TITLE}</div>", unsafe_allow_html=True)
    with st.container(key="panav_home" + ("_cur" if current == "home" else "")):
        st.page_link(pages["home"], label="Home", icon=PAGE["home"].icon)
    for g in GROUPS:
        with st.container(key=f"panav_{g.key}"), st.expander(g.title, expanded=g.key == cur_group, icon=g.icon):
            st.caption(g.question)
            for p in pages_in(g.key):
                with st.container(key=f"papg_{p.key}" + ("_cur" if p.key == current else "")):
                    st.page_link(pages[p.key], label=p.title, icon=p.icon)


def header(current: str, company: str, as_of, scenario: str, extras: list[str] | None = None) -> None:
    """Breadcrumb (group chip and its question), the page title and one grey context line."""
    p = PAGE[current]
    if p.group:
        g = GROUP[p.group]
        st.markdown(f'<div class="pa-crumb"><span class="pa-chip" style="background:{g.color}">{g.title}</span>'
                    f'&nbsp; <i>{g.question}</i></div>', unsafe_allow_html=True)
    st.title(p.title if p.key != "home" else APP_TITLE)
    parts = [f"**{company}**", f"as of {pd.Timestamp(as_of):%a %d %b %Y}", *[e for e in (extras or []) if e], f"**{scenario}**"]
    st.caption(" · ".join(parts))


def section(text: str) -> None:
    """Section heading: 1.05 rem bold navy."""
    st.markdown(f"<div class='pa-h'>{text}</div>", unsafe_allow_html=True)


def related(pages: dict, current: str) -> None:
    keys = RELATED.get(current, ())
    if not keys:
        return
    st.divider()
    cols = st.columns([0.6] + [1.0] * len(keys) + [max(0.1, 3.0 - len(keys))])
    cols[0].markdown('<div class="pa-related">Related</div>', unsafe_allow_html=True)
    for c, k in zip(cols[1:], keys, strict=False):
        c.page_link(pages[k], label=PAGE[k].title, icon=PAGE[k].icon)


_BASE_CSS = """
.stMainBlockContainer{padding-top:1.1rem}
.pa-brand{font-weight:800;font-size:1.02rem;color:#1F3A5F;margin:-.6rem 0 .5rem 2px;letter-spacing:.01em}
.pa-crumb{font-size:.8rem;color:#5B6770;margin-bottom:-.4rem;padding-top:.5rem}
.pa-chip{display:inline-block;color:#FFFFFF;font-weight:700;border-radius:10px;padding:1px 10px;font-style:normal}
.pa-related{font-size:.85rem;color:#5B6770;padding-top:.45rem;font-weight:600}
.pa-card{border-top:5px solid #A0AEC0;border-radius:4px;padding:8px 2px 4px 2px;margin-top:-6px}
.pa-card .t{font-weight:700;font-size:.95rem}
.pa-card .q{font-size:.76rem;color:#5B6770;min-height:2.1em}
.pa-card .k{font-size:1.45rem;font-weight:700;margin:4px 0 0 0;color:#16212B}
.pa-card .kl{font-size:.78rem;color:#5B6770}
.pa-card .tr{font-size:.8rem;margin-top:4px}
.pa-badge{display:inline-block;font-size:.72rem;font-weight:700;border-radius:10px;padding:1px 8px;color:#FFFFFF;float:right}
.pa-h{font-size:1.05rem;font-weight:700;color:#1F3A5F;margin:.9rem 0 .25rem 0}
.pa-note{font-size:.85rem;color:#5B6770}

/* top bar: data source, plants, data status */
.st-key-pa_topbar{background:#1F3A5F;border-radius:8px;padding:12px 12px 8px 12px;gap:0}
.st-key-pa_topbar [data-testid="stHorizontalBlock"]{align-items:center;gap:.6rem}
.st-key-pa_topbar [data-testid="stElementContainer"]{margin-bottom:0}
.st-key-pa_topbar .pa-tb-label{color:#C9D6E5;font-size:.72rem;font-weight:700;text-transform:uppercase;letter-spacing:.04em;
  line-height:1;margin:0 0 2px 2px}
.stMainBlockContainer .st-key-pa_topbar [data-testid="stPageLink-NavLink"]{background:#FFFFFF;border:1px solid #FFFFFF;margin:0}
.stMainBlockContainer .st-key-pa_topbar [data-testid="stPageLink-NavLink"]:hover{background:#E4E9F0}
.stMainBlockContainer .st-key-pa_topbar [data-testid="stPageLink-NavLink"] p,
.stMainBlockContainer .st-key-pa_topbar [data-testid="stPageLink-NavLink"] span{color:#1F3A5F}
.st-key-pa_topbar [data-testid="stCaptionContainer"],.st-key-pa_topbar [data-testid="stWidgetLabel"] p,
.st-key-pa_topbar [data-testid="stCheckbox"] p{color:#E2E8F0}
.st-key-pa_topbar button[data-testid="stPopoverButton"]{background:#FFFFFF;border:1px solid #FFFFFF}

/* everything clickable in the page looks like a button */
.stMainBlockContainer [data-testid="stPageLink-NavLink"]{background:#F4F6F9;border:1px solid #AAB7C6;border-radius:6px;
  padding:4px 12px;margin:2px 0}
.stMainBlockContainer [data-testid="stPageLink-NavLink"]:hover{background:#E4E9F0;border-color:#1F3A5F}
.stMainBlockContainer [data-testid="stPageLink-NavLink"] p{font-weight:600;color:#1F3A5F}
.stMainBlockContainer button[data-testid="stBaseButton-secondary"],
.stMainBlockContainer [data-testid="stDownloadButton"] button{background:#EEF2F7;border:1px solid #9FB3CB;font-weight:600}
.stMainBlockContainer button[data-testid="stBaseButton-secondary"]:hover,
.stMainBlockContainer [data-testid="stDownloadButton"] button:hover{background:#DCE6F2;border-color:#1F3A5F}
.stMainBlockContainer button[data-testid="stBaseButton-tertiary"]{justify-content:flex-start;text-align:left;width:100%;
  background:#EEF2F6;border:1px solid #D5DDE6;border-left:4px solid #2B6CB0;border-radius:4px;padding:3px 8px;min-height:1.8rem}
.stMainBlockContainer button[data-testid="stBaseButton-tertiary"]:hover{filter:brightness(.96)}
.stMainBlockContainer button[data-testid="stBaseButton-tertiary"] div{justify-content:flex-start;text-align:left}
.stMainBlockContainer button[data-testid="stBaseButton-tertiary"] p{text-align:left;font-size:.84rem;color:#16212B}
[class*="st-key-paalert_Critical"] button[data-testid="stBaseButton-tertiary"]{background:#FDECEC;border-color:#F3C1C1;
  border-left-color:#C53030}
[class*="st-key-paalert_Warning"] button[data-testid="stBaseButton-tertiary"]{background:#FDF3E3;border-color:#F0D9B0;
  border-left-color:#C9861A}
.stMainBlockContainer [data-testid="stExpander"] summary{background:#F1F4F8;border-radius:6px}
.stMainBlockContainer [data-testid="stExpander"] summary:hover{background:#E2E8F0}
.stMainBlockContainer button[data-baseweb="tab"]{background:#EEF2F7;border-radius:8px 8px 0 0;padding:4px 14px;margin-right:4px}
.stMainBlockContainer button[data-baseweb="tab"][aria-selected="true"]{background:#1F3A5F}
.stMainBlockContainer button[data-baseweb="tab"][aria-selected="true"] p{color:#FFFFFF;font-weight:700}

/* at-a-glance tiles: tinted by status */
[class*="st-key-glance_"]{border-radius:8px;padding:6px 10px 4px 10px;border-left:6px solid #A0AEC0;background:#F1F4F8}
[class*="st-key-glance_"] [data-testid="stMetric"]{background:transparent;border:none;box-shadow:none;padding:0}
[class*="st-key-glance_Green"]{background:#E6F4EA;border-left-color:#1E8449}
[class*="st-key-glance_Amber"]{background:#FDF3E3;border-left-color:#C9861A}
[class*="st-key-glance_Red"]{background:#FDECEC;border-left-color:#C53030}
[class*="st-key-glance_Info"]{background:#EEF2F6;border-left-color:#4F6475}

/* sidebar: one colour per group */
section[data-testid="stSidebar"] div[data-testid="stExpander"] details{border:none}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{border-radius:6px;padding:2px 8px;margin:1px 0}
section[data-testid="stSidebar"] [class*="st-key-panav_home"] [data-testid="stPageLink-NavLink"]{background:#1F3A5F}
section[data-testid="stSidebar"] [class*="st-key-panav_home"] [data-testid="stPageLink-NavLink"] p,
section[data-testid="stSidebar"] [class*="st-key-panav_home"] [data-testid="stPageLink-NavLink"] span{color:#FFFFFF;font-weight:700}
"""


def _group_css() -> str:
    rows = []
    for g in GROUPS:
        k, c = g.key, g.color
        rows.append(
            f".st-key-panav_{k} summary{{background:{tint(c, .09)};border-left:4px solid {c};border-radius:4px}}"
            f".st-key-panav_{k} summary:hover{{background:{tint(c, .18)}}}"
            f".st-key-panav_{k} summary p{{font-weight:700;color:{c}}}"
            f".st-key-panav_{k} summary [data-testid='stIconMaterial']{{color:{c}}}"
            f".st-key-panav_{k} [data-testid='stPageLink-NavLink']{{background:#FFFFFF;border:1px solid {tint(c, .2)}}}"
            f".st-key-panav_{k} [data-testid='stPageLink-NavLink']:hover{{background:{tint(c, .12)};border-color:{c}}}"
        )
        for p in pages_in(k):
            rows.append(f".st-key-papg_{p.key}_cur [data-testid='stPageLink-NavLink']{{background:{c};border-color:{c}}}"
                        f".st-key-papg_{p.key}_cur [data-testid='stPageLink-NavLink'] p,"
                        f".st-key-papg_{p.key}_cur [data-testid='stPageLink-NavLink'] span{{color:#FFFFFF;font-weight:700}}")
    return "\n".join(rows)


CSS = "<style>" + _BASE_CSS + _group_css() + "</style>"


def apply_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
