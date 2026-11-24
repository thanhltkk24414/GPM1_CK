"""Dark terminal look, one-line header, sparkline KPI cards, alert feed and the extra liquidity filters (OBI3, slippage, time window).

SAMPLE DATA (tests/fixtures/sample_db.py: invented symbols) and tiny hand-made frames. The queries that existed before are not changed:
the new `window` argument defaults to None and then behaves exactly as before.
"""
import re
import tomllib
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import charts
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src" / "liquidity_lens" / "app" / "static" / "style.css").read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------ alert feed
EPISODES = pd.DataFrame({
    "symbol": ["AAA", "BBB", "CCC", "DDD"], "board": ["HOSE", "HNX", "UPCOM", "HOSE"], "metric": ["obi3", "volume", "spread_bps", "obi3"],
    "start": pd.to_datetime(["2026-11-18 09:20", "2026-11-18 10:00", "2026-11-18 14:10", "2026-11-18 14:20"]).tz_localize("Asia/Ho_Chi_Minh"),
    "end": pd.to_datetime(["2026-11-18 09:22", "2026-11-18 10:03", "2026-11-18 14:12", "2026-11-18 14:25"]).tz_localize("Asia/Ho_Chi_Minh"),
    "n_alerts": [3, 2, 1, 4], "duration_minutes": [3, 4, 3, 6], "peak_z": [4.3, -5.6, 9.1, 3.0], "peak_severity": ["WATCH", "ALERT", "ALERT", "WATCH"],
})




def test_feed_up_to_a_replayed_minute_and_empty():
    rows = v.alert_feed_episodes(EPISODES, upto=pd.Timestamp("2026-11-18 10:00+07:00"))
    assert list(rows["symbol"]) == ["BBB", "AAA"]                                                           # DDD and CCC have not started
    assert v.alert_feed_episodes(EPISODES.iloc[0:0]).empty
    assert list(v.alert_feed_episodes(EPISODES, limit=2)["symbol"]) == ["DDD", "CCC"]                       # newest end first, limited


# ------------------------------------------------------------------------------------------ filters
def test_obi_filter():
    t = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "obi3_median": [0.5, -0.4, 0.1, float("nan")]})
    assert v.OBI_FILTERS == ("Tất cả", "Sổ nghiêng về bên mua (OBI3 > +0,3)", "Sổ nghiêng về bên bán (OBI3 < -0,3)")
    assert list(v.apply_obi_filter(t, "Tất cả")["symbol"]) == ["A", "B", "C", "D"]
    assert list(v.apply_obi_filter(t, v.OBI_FILTERS[1])["symbol"]) == ["A"]
    assert list(v.apply_obi_filter(t, v.OBI_FILTERS[2])["symbol"]) == ["B"]


def test_slippage_filter_drops_symbols_without_a_number():
    t = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "slip_buy_100m_median": [5.0, 20.0, 40.0, float("nan")]})
    assert v.SLIPPAGE_FILTERS == ("Tất cả", "< 10 bps", "< 25 bps")
    assert list(v.apply_slippage_filter(t, "Tất cả")["symbol"]) == ["A", "B", "C", "D"]
    assert list(v.apply_slippage_filter(t, "< 10 bps")["symbol"]) == ["A"]
    assert list(v.apply_slippage_filter(t, "< 25 bps")["symbol"]) == ["A", "B"]                              # "not deep enough" (NaN) never passes


def test_time_windows():
    assert list(v.WINDOWS) == ["Cả phiên", "Phiên sáng", "Phiên chiều", "Cuối phiên 14:00-14:29"]
    assert v.window_bounds("Cả phiên") is None
    assert v.window_bounds("Phiên sáng") == ("09:00", "11:29")
    assert v.window_bounds("Phiên chiều") == ("13:00", "14:59")
    assert v.window_bounds("Cuối phiên 14:00-14:29") == ("14:00", "14:29")


# ------------------------------------------------------------------------------------------ queries with a window
@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("term") / "s.db"))
    yield c
    c.close()


def test_default_window_changes_nothing(conn):
    a = q.liquidity_ranking(conn, S.DAY)
    b = q.liquidity_ranking(conn, S.DAY, window=None)
    pd.testing.assert_frame_equal(a, b)
    assert list(a.columns) == q.RANKING_COLUMNS


def test_window_restricts_the_bars_the_ranking_is_computed_from(conn):
    full = q.liquidity_ranking(conn, S.DAY).set_index("symbol")
    early = q.liquidity_ranking(conn, S.DAY, window=("09:00", "09:30")).set_index("symbol")
    assert 0 < early["n_bars"].sum() < full["n_bars"].sum()
    assert early["volume_total"].sum() <= full["volume_total"].sum()
    bars = q.day_bars(conn, S.DAY)
    hhmm = bars["minute"].dt.strftime("%H:%M")
    assert int(early["n_bars"].sum()) == int(((hhmm >= "09:00") & (hhmm <= "09:30")).sum())
    assert q.liquidity_ranking(conn, S.DAY, window=("13:00", "14:59")).empty                                # the sample has no afternoon


def test_symbol_window_stats(conn):
    s = q.symbol_window_stats(conn, S.DAY)
    assert list(s.columns) == q.WINDOW_STATS_COLUMNS and {"AAA", "HHH", "UUU"} <= set(s["symbol"])
    bars = q.day_bars(conn, S.DAY)
    aaa = bars[bars.symbol == "AAA"]["obi3"].median()
    assert s.loc[s.symbol == "AAA", "obi3_median"].iloc[0] == pytest.approx(aaa)
    assert q.symbol_window_stats(conn, S.DAY, window=("13:00", "14:59")).empty
    assert set(q.symbol_window_stats(conn, S.DAY, board="HNX")["symbol"]) == {"HHH"}


def test_slippage_ranking_in_a_window_uses_the_last_snapshot_inside_it(conn):
    early = q.slippage_ranking(conn, S.DAY, q=1_000_000, window=("09:00", "09:30"))
    late = q.slippage_ranking(conn, S.DAY, q=1_000_000)
    e, l = early.set_index("symbol"), late.set_index("symbol")
    assert (e["snapshot_ts"] <= pd.Timestamp(f"{S.DAY} 09:31+07:00")).all()
    assert (l["snapshot_ts"].loc[e.index] >= e["snapshot_ts"]).all()
    assert q.slippage_ranking(conn, S.DAY, q=1_000_000, window=("13:00", "14:59")).empty


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    return at


def _md(at):
    """Markdown and st.html text of the page."""
    parts = [e.value for e in at.markdown]
    for e in at.get("html"):
        parts.append(getattr(e, "value", None) or e.proto.body)
    return "\n".join(parts)






def test_ranking_page_has_the_alert_feed_and_a_button_to_the_alerts_page(page):
    md = _md(page)
    assert "Đợt cảnh báo nổi bật" in md and "ll-alerts" in md
    btn = [b for b in page.button if "Xem tất cả cảnh báo" in b.label]
    assert len(btn) == 1
    btn[0].click().run()
    assert page.sidebar.radio[0].value == "Cảnh báo" and not page.exception


def test_the_three_extra_filters_exist_and_the_window_changes_the_table(page):
    labels = {s.label: s for s in page.selectbox}
    assert {"Hướng OBI3", "Slippage mua 100 triệu", "Khung giờ"} <= set(labels)
    assert tuple(labels["Hướng OBI3"].options) == v.OBI_FILTERS and tuple(labels["Slippage mua 100 triệu"].options) == v.SLIPPAGE_FILTERS
    assert tuple(labels["Khung giờ"].options) == tuple(v.WINDOWS)
    labels["Khung giờ"].select("Phiên chiều").run()                                          # the sample has no afternoon bars
    assert not page.exception and any("Không có thanh phút" in i.value or "Không có mã" in i.value for i in page.info)


def test_slippage_filter_in_the_page_leaves_no_symbol_when_none_is_deep_enough(page):
    s = {x.label: x for x in page.selectbox}["Slippage mua 100 triệu"]
    s.select("< 10 bps").run()
    assert not page.exception and any("Không có mã nào khớp" in i.value for i in page.info)            # the sample books are too thin for 100 million
