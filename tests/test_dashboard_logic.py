"""Logic behind the dashboard: alert episodes, threshold info, status and summary helpers (no UI).

Data is SAMPLE DATA (tests/fixtures/sample_db.py, invented symbols) or hand-made rows; none of it is market data.
"""
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics.calibration import count_episodes
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board
from tests.fixtures import sample_db as S

DAY = S.DAY


def _alert_db(tmp_path, rows):
    conn = init_db(tmp_path / "a.db")
    save_symbol_board(conn, {"AAA": "HOSE", "BBB": "HNX"})
    with conn:
        conn.executemany(
            "INSERT INTO alerts (symbol, minute, metric, value, z, severity, message) VALUES (?, ?, ?, ?, ?, ?, 'sample')",
            [(s, f"{DAY}T{hh:02d}:{mm:02d}:00+07:00", m, 1.0, z, sev) for s, m, hh, mm, z, sev in rows],
        )
    conn.close()
    return q.connect_ro(tmp_path / "a.db")


ROWS = [
    ("AAA", "obi3", 10, 0, 2.7, "WATCH"), ("AAA", "obi3", 10, 3, -4.5, "ALERT"), ("AAA", "obi3", 10, 8, 3.0, "WATCH"),
    ("AAA", "obi3", 10, 20, 2.8, "WATCH"),          # 12 minutes later: a new episode
    ("AAA", "volume", 10, 1, 5.0, "WATCH"),         # other metric: its own episode
    ("BBB", "obi3", 10, 1, 2.7, "WATCH"),           # other symbol (HNX)
]


# ------------------------------------------------------------------------------------------ episodes
def test_alert_episodes_merge_same_symbol_and_metric_within_five_minutes(tmp_path):
    conn = _alert_db(tmp_path, ROWS)
    e = q.alert_episodes(conn, day=DAY)
    assert list(e.columns) == q.EPISODE_COLUMNS
    assert len(e) == 4
    first = e[(e.symbol == "AAA") & (e.metric == "obi3")].iloc[0]
    assert first.start == pd.Timestamp(f"{DAY} 10:00", tz=TZ) and first.end == pd.Timestamp(f"{DAY} 10:08", tz=TZ)
    assert first.n_alerts == 3 and first.duration_minutes == 9
    assert first.peak_z == -4.5 and first.peak_severity == "ALERT"      # signed z of the largest |z|; worst severity
    assert first.board == "HOSE"
    second = e[(e.symbol == "AAA") & (e.metric == "obi3")].iloc[1]
    assert second.n_alerts == 1 and second.duration_minutes == 1 and second.peak_severity == "WATCH"


def test_alert_episodes_agree_with_count_episodes(tmp_path):
    conn = _alert_db(tmp_path, ROWS)
    raw = [(s, m, f"{DAY}T{hh:02d}:{mm:02d}:00+07:00") for s, m, hh, mm, _, _ in ROWS]
    for gap in (0, 2, 5, 15):
        assert len(q.alert_episodes(conn, day=DAY, gap_minutes=gap)) == count_episodes(raw, gap)


def test_alert_episodes_keeps_the_alerts_table_unchanged_and_filters(tmp_path):
    conn = _alert_db(tmp_path, ROWS)
    q.alert_episodes(conn, day=DAY)
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == len(ROWS)
    assert set(q.alert_episodes(conn, day=DAY, board="HNX")["symbol"]) == {"BBB"}
    assert set(q.alert_episodes(conn, day=DAY, metric="volume")["metric"]) == {"volume"}
    assert set(q.alert_episodes(conn, day=DAY, symbol="AAA")["symbol"]) == {"AAA"}


def test_alert_episodes_empty_is_typed(tmp_path):
    conn = _alert_db(tmp_path, ROWS)
    e = q.alert_episodes(conn, day=datetime(2026, 11, 19).date())
    assert e.empty and list(e.columns) == q.EPISODE_COLUMNS
    assert e["n_alerts"].dtype.kind == "i" and str(e["start"].dt.tz) == "Asia/Ho_Chi_Minh"


# ------------------------------------------------------------------------------------------ thresholds
@pytest.fixture(scope="module")
def sample_conn(tmp_path_factory):
    path = S.build_sample_db(tmp_path_factory.mktemp("d") / "sample.db")
    c = q.connect_ro(path)
    yield c
    c.close()


def test_alert_thresholds_from_calibration_sessions(sample_conn):
    t = q.alert_thresholds(sample_conn)
    assert list(t.columns) == q.THRESHOLD_COLUMNS
    assert set(t["metric"]) <= {"obi3", "spread_bps", "volume"} and len(t) >= 1
    assert (t["watch"] < t["alert"]).all()
    assert t["provisional"].all() and (t["n_sessions"] == 1).all()          # one calibration session so far
    assert (t["calibration_dates"] == "2026-11-18").all()            # the calibration sessions that have z-scores in the sample database (config lists four since 25/11/2026)


def test_alert_thresholds_empty_when_calibration_dates_have_no_z(sample_conn):
    t = q.alert_thresholds(sample_conn, dates=["2026-12-01"])
    assert t.empty and list(t.columns) == q.THRESHOLD_COLUMNS


# ------------------------------------------------------------------------------------------ connection status
def _status(last, age, recent, total=1000, event=None):
    return pd.DataFrame([{
        "last_received_at": pd.Timestamp(last) if last else pd.NaT, "age_seconds": age, "frames_recent": recent,
        "window_minutes": 5, "frames_total": total, "last_event": event, "last_event_at": pd.NaT,
    }])


WED_10 = datetime(2026, 11, 18, 10, 0, tzinfo=TZ)
WED_16 = datetime(2026, 11, 18, 16, 0, tzinfo=TZ)
SAT_10 = datetime(2026, 11, 21, 10, 0, tzinfo=TZ)


def test_connection_status_ok_when_data_is_fresh():
    s = v.connection_status(_status("2026-11-18 09:59:40+07:00", 20.0, 500), WED_10)
    assert s.level == "ok" and "20" in s.detail and "500" in s.detail


def test_connection_status_error_when_last_event_is_a_disconnect_and_data_is_stale():
    s = v.connection_status(_status("2026-11-18 09:50:00+07:00", 600.0, 0, event="DISCONNECT"), WED_10)
    assert s.level == "error" and "DISCONNECT" in s.detail


def test_connection_status_is_lost_when_stale_during_trading_hours_without_a_disconnect_event():
    s = v.connection_status(_status("2026-11-18 09:50:00+07:00", 600.0, 0, event="SUBSCRIBE_ACK"), WED_10)      # Task 4: one "lost" state
    assert s.level == "error" and s.label == "Mất kết nối / collector dừng" and "có thể đã dừng" in s.detail


def test_connection_status_idle_outside_trading_hours_and_weekend():
    assert v.connection_status(_status("2026-11-18 15:00:05+07:00", 3600.0, 0, event="SESSION_SUMMARY"), WED_16).level == "idle"
    assert v.connection_status(_status("2026-11-20 15:00:05+07:00", 86400.0, 0), SAT_10).level == "idle"


def test_connection_status_none_without_data():
    s = v.connection_status(_status(None, float("nan"), 0, total=0), WED_10)
    assert s.level == "none" and "Chưa có dữ liệu" in s.label


def test_connection_status_says_it_is_inferred_from_the_database():
    s = v.connection_status(_status("2026-11-18 09:59:40+07:00", 20.0, 500), WED_10)
    assert "suy ra" in s.caption.lower()


# ------------------------------------------------------------------------------------------ summaries
def test_ranking_summary_has_at_least_three_aggregate_metrics(sample_conn):
    r = q.liquidity_ranking(sample_conn, DAY)
    sm = v.ranking_summary(r)
    assert sm["n_symbols"] == 3 and sm["total_volume"] == int(r["volume_total"].sum()) and sm["n_bars"] == int(r["n_bars"].sum())
    assert sm["median_spread_bps"] == pytest.approx(float(np.median(r["spread_bps_median"])))
    assert sm["tightest_symbol"] == r.iloc[0]["symbol"]


def test_ranking_summary_empty_gives_none_not_zero():
    sm = v.ranking_summary(q.liquidity_ranking(init_db_conn(), DAY))
    assert sm["n_symbols"] == 0 and sm["median_spread_bps"] is None and sm["tightest_symbol"] is None
    assert sm["total_volume"] is None


def init_db_conn():
    import sqlite3
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    return c


def test_alert_summary_counts(tmp_path):
    conn = _alert_db(tmp_path, ROWS)
    a, e = q.alerts_list(conn, day=DAY), q.alert_episodes(conn, day=DAY)
    sm = v.alert_summary(a, e)
    assert sm == {"n_alerts": 6, "n_episodes": 4, "n_alert_severity": 1, "n_symbols": 2}
    assert v.alert_summary(a.iloc[0:0], e.iloc[0:0]) == {"n_alerts": 0, "n_episodes": 0, "n_alert_severity": 0, "n_symbols": 0}


# ------------------------------------------------------------------------------------------ labels and texts
def test_threshold_banner_is_provisional_until_final(sample_conn):
    banner = v.threshold_banner(q.alert_thresholds(sample_conn))
    assert banner.provisional and "ngưỡng tạm thời, hiệu chỉnh trong mẫu" in banner.text
    final = q.alert_thresholds(sample_conn).assign(provisional=False)
    assert not v.threshold_banner(final).provisional and "tạm thời" not in v.threshold_banner(final).text


def test_threshold_banner_without_thresholds_says_so():
    empty = q.alert_thresholds(init_db_conn(), dates=["2026-12-01"])
    b = v.threshold_banner(empty)
    assert b.provisional and "chưa" in b.text.lower()


def test_volume_alert_note_says_volume_increase():
    assert "volume tăng bất thường" in v.METRIC_NOTES["volume"]
    assert set(v.METRIC_NOTES) == {"obi3", "spread_bps", "volume"}


def test_disclaimer_covers_obi_zscore_and_advice():
    text = v.DISCLAIMER.lower()
    assert "không dự báo giá" in text and "không phải khuyến nghị" in text
    assert "obi" in text and "z-score" in text
    forbidden = ("nên mua", "nên bán", "thao túng")
    assert not any(w in text for w in forbidden)


def test_methods_text_mentions_formulas_and_limits():
    text = v.METHODS_MARKDOWN
    for needle in ("spread_bps", "OBI", "3 mức", "p95", "p99", "Asia/Ho_Chi_Minh"):
        assert needle in text, needle


def test_window_is_described_in_bars_not_minutes_and_the_spread_floor_is_mentioned():
    texts = [v.METHODS_MARKDOWN, *v.METRIC_NOTES.values()]
    assert not any("30 phút" in t for t in texts)
    assert "30 thanh" in v.METHODS_MARKDOWN and "31 phút" in v.METHODS_MARKDOWN
    assert "sàn" in v.METHODS_MARKDOWN and "10%" in v.METHODS_MARKDOWN
    assert "30 thanh" in v.METRIC_NOTES["volume"]
