"""Every page of the Streamlit app renders on the sample data without an exception, and the registry is consistent."""

import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))
import navigation as nav  # noqa: E402

APP = str(APP_DIR / "streamlit_app.py")
OLD_TABS = ["Overview", "Downtime", "Energy and cost", "Quality", "Load-out", "Findings", "Data check", "Fix data", "Export"]


def _open(page: str, **state) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=180)
    for k, v in state.items():
        at.session_state[k] = v
    at.session_state[nav.GOTO] = page
    at.run()
    return at


def test_registry_is_consistent():
    keys = [p.key for p in nav.PAGES]
    assert len(keys) == len(set(keys))
    assert len({p.url for p in nav.PAGES}) == len(keys)
    for g in nav.GROUPS:
        assert 1 <= len(nav.pages_in(g.key)) <= 6, g.key
    for k, rel in nav.RELATED.items():
        assert k in nav.PAGE and all(r in nav.PAGE and r != k for r in rel)
    assert all(p.key in nav.RELATED for p in nav.PAGES)


def test_every_old_tab_has_a_new_page():
    for tab in OLD_TABS:
        assert any(p.replaces.startswith(tab) or f"+ {tab}" in p.replaces for p in nav.PAGES), tab


def test_app_runs():
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value == nav.APP_TITLE
    assert len(at.metric) == 6


@pytest.mark.parametrize("page", [p.key for p in nav.PAGES if p.key != "home"])
def test_page_renders(page):
    at = _open(page)
    assert not at.exception, [e.value for e in at.exception]
    assert at.title[0].value == nav.PAGE[page].title


def test_home_alert_opens_page_with_filter():
    at = _open("control", q_plant="P01")
    assert not at.exception, [e.value for e in at.exception]
    assert at.selectbox(key="q_plant").value == "P01"
