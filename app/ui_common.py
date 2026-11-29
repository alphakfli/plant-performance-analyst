"""Shared look and feel for FlowLine Materials Planner and ShopFloor Planner.

Keep this file identical in both repositories (app/ui_common.py), so the two apps read as one suite: the same
colours, status colours, chart style, page header and Gantt conventions (due date = vertical line, today = dotted).
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---- palette (same in .streamlit/config.toml)
NAVY = "#1F3A5F"
INK = "#16212B"
INK2 = "#5B6770"
GRID = "#E3E8EC"
BG = "#F7F9FA"
PANEL = "#FFFFFF"
GREEN = "#1E8449"
AMBER = "#C9861A"
RED = "#C53030"
BLUE = "#2B6CB0"
NEUTRAL = "#A0AEC0"
DUE = RED

# One meaning per colour in both apps: green = on time / clear, amber = at risk, red = late / blocked, grey = in build
STATUS_COLOR = {
    "On time": GREEN, "Clear to build": GREEN, "Clear by start": "#48A868", "Ready now": GREEN, "Ready by release": "#48A868",
    "At risk": AMBER, "At risk (<=2d buffer)": AMBER, "Material delay": AMBER, "Design hold": AMBER,
    "Late": RED, "Beyond horizon": "#7B1F1F", "After horizon": NEUTRAL,
    "In build": NEUTRAL, "In progress": NEUTRAL, "Built": "#CBD2D9", "Completed": "#CBD2D9",
}
SEVERITY_ICON = {"Critical": "🔴", "Warning": "🟠", "Info": "🔵"}
RAG_COLOR = {"Green": GREEN, "Amber": AMBER, "Red": RED}

CSS = """<style>
.block-container{padding-top:1.2rem;padding-bottom:2rem;padding-left:2rem;padding-right:2rem;max-width:100%}
h1{font-size:1.75rem !important;margin-bottom:0 !important}
h2,h3{color:#16212B}
div[data-testid="stMetricValue"]{font-size:1.5rem}
div[data-testid="stMetricLabel"] p{font-size:.82rem;color:#5B6770}
div[data-testid="stMetric"]{background:#FFFFFF;border:1px solid #E3E8EC;border-radius:8px;padding:8px 12px}
button[data-baseweb="tab"] p{font-size:.92rem}
.suite-bar{font-size:.8rem;color:#5B6770;margin:-.2rem 0 .6rem 0}
.suite-bar b{color:#1F3A5F}
.sqdcc-card{border:1px solid #E3E8EC;border-radius:8px;padding:10px 12px;background:#FFFFFF;height:100%}
.sqdcc-green{border-top:5px solid #1E8449}
.sqdcc-amber{border-top:5px solid #C9861A}
.sqdcc-red{border-top:5px solid #C53030}
</style>"""


def apply_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(app: str, role: str, company: str, as_of, scenario: str, extras: Iterable[str] = (), link: str = "") -> None:
    """Title, one context line, and the suite bar that says which app owns what and how they are linked."""
    st.title(app)
    parts = [f"**{company}**", f"as of {pd.Timestamp(as_of):%a %d %b %Y}", *[e for e in extras if e], f"**{scenario}**"]
    st.caption(" · ".join(parts))
    st.markdown(f'<div class="suite-bar"><b>{role}</b> · Material: FlowLine Materials Planner · Capacity and floor: '
                f'ShopFloor Planner{" · " + link if link else ""}</div>', unsafe_allow_html=True)


def style_fig(fig: go.Figure, height: int = 340, **kw) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=10, r=12, t=36, b=12), plot_bgcolor=PANEL, paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(size=12, color=INK), legend=dict(orientation="h", y=1.1, x=0, title=None),
                      hoverlabel=dict(bgcolor="white"), **kw)
    fig.update_xaxes(showgrid=True, gridcolor=GRID, linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def add_today(fig: go.Figure, as_of) -> go.Figure:
    """Dotted vertical line at the planning date, labelled Today."""
    x = pd.Timestamp(as_of)
    fig.add_shape(type="line", x0=x, x1=x, y0=0, y1=1, xref="x", yref="paper", line=dict(color=NAVY, dash="dot", width=1.2))
    fig.add_annotation(x=x, y=0, xref="x", yref="paper", text="Today", showarrow=False, yanchor="bottom", xanchor="left",
                       xshift=3, font=dict(size=10, color=NAVY), bgcolor="rgba(255,255,255,0.8)")
    return fig


def add_due_lines(fig: go.Figure, rows: list[str], dues: list, label: str = "Due date", color: str = DUE) -> go.Figure:
    """Draw each row's due date as a short vertical line across that row (not a dot), with a hover and a legend entry.

    ``rows`` are the y categories in display order (top first); ``dues`` the matching dates (NaT = none). The y axis is
    fixed to that order so the line sits on its own row.
    """
    for i, due in enumerate(dues):
        if due is None or pd.isna(due):
            continue
        d = pd.Timestamp(due)
        fig.add_shape(type="line", x0=d, x1=d, y0=i - 0.45, y1=i + 0.45, xref="x", yref="y",
                      line=dict(color=color, width=2.5), layer="above")
    ok = [(r, pd.Timestamp(d)) for r, d in zip(rows, dues, strict=False) if d is not None and pd.notna(d)]
    if ok:
        fig.add_trace(go.Scatter(x=[d for _, d in ok], y=[r for r, _ in ok], mode="markers", showlegend=False,
                                 marker=dict(size=16, color="rgba(0,0,0,0)"), name=label,
                                 hovertemplate=f"{label} %{{x|%d %b %Y}}<extra>%{{y}}</extra>"))
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=color, width=2.5), name=label))
    fig.update_yaxes(categoryorder="array", categoryarray=list(rows), autorange="reversed", title=None)
    return fig
