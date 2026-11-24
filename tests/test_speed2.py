"""Speed round 2: process-level cache with a warm-up thread, alert episodes in SQL (equal to the earlier pandas rule), charts drawn after the first paint.
SAMPLE DATA only (tests/fixtures/sample_db.py)."""
import sqlite3
import threading
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import data_access as da
from liquidity_lens.app import queries as q
from liquidity_lens.app import warmup
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")


@pytest.fixture()
def path(tmp_path):
    return str(S.build_sample_db(tmp_path / "s.db"))


# ------------------------------------------------------------------------------------------ the shared cache
def test_the_cache_returns_what_the_query_returns_and_asks_only_once(path, monkeypatch):
    da.clear()
    calls = Counter()
    real = q.available_days

    def spy(conn, *a, **k):
        calls["n"] += 1
        return real(conn, *a, **k)

    monkeypatch.setattr(q, "available_days", spy)
    first = da.call(path, "available_days")
    second = da.call(path, "available_days")
    assert calls["n"] == 1 and first.equals(second) and first is not second            # a copy: a caller that changes it cannot spoil the cache
    first["day"] = None
    assert da.call(path, "available_days")["day"].notna().all()


def test_the_cache_is_dropped_when_the_database_changes_and_by_clear(path, monkeypatch):
    da.clear()
    calls = Counter()
    real = q.available_days
    monkeypatch.setattr(q, "available_days", lambda conn, *a, **k: (calls.update(n=1), real(conn, *a, **k))[1])
    da.call(path, "available_days")
    con = sqlite3.connect(path)
    with con:
        con.execute("INSERT INTO collector_events (ts, event, detail) VALUES ('2026-11-18T15:00:00.000+07:00', 'X', '')")
    con.close()
    da.call(path, "available_days")
    assert calls["n"] == 2
    da.clear()
    da.call(path, "available_days")
    assert calls["n"] == 3


def test_the_cache_is_safe_for_threads(path):
    da.clear()
    out = []

    def work():
        out.append(len(da.call(path, "liquidity_ranking", (S.DAY,), (("board", None), ("window", None)))))

    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert out == [3] * 6


# ------------------------------------------------------------------------------------------ warm-up
HEAVY = ("liquidity_ranking", "trade_summary", "alerts_list", "alert_episodes", "liquidity_trends", "symbol_window_stats", "market_timeline", "data_gaps",
         "available_days", "sample_info", "alert_thresholds")


def test_after_the_warm_up_the_first_page_asks_no_heavy_query(path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    da.clear()
    warmup.warm(path)                                                                  # what the launcher does in a background thread at start
    calls = Counter()
    for name in HEAVY:
        orig = getattr(q, name)

        def spy(*a, _orig=orig, _name=name, **k):
            calls[_name] += 1
            return _orig(*a, **k)

        monkeypatch.setattr(q, name, spy)
    config.DB_PATH = Path(path)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    assert +calls == Counter(), dict(calls)                                            # every query of the first page came from the cache


def test_warm_up_uses_the_newest_day_and_never_raises(path, tmp_path):
    da.clear()
    assert warmup.warm(path) > 0
    assert warmup.warm(str(tmp_path / "missing.db")) == 0                               # no database: nothing to warm, no error
    t = warmup.start_in_background(path)
    t.join(30)
    assert not t.is_alive() and t.daemon


def test_the_launcher_command_line(monkeypatch):
    from liquidity_lens.app import serve

    seen = {}
    monkeypatch.setattr(serve, "_run_streamlit", lambda argv: seen.setdefault("argv", argv) or 0)
    monkeypatch.setattr(serve, "start_in_background", lambda path: seen.setdefault("warm", path))
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    serve.main(["--db", "x.db", "--port", "8800"])
    assert config.DB_PATH == Path("x.db")                                                  # the dashboard process reads the database given to the launcher
    assert seen["warm"] == "x.db"
    assert seen["argv"][:2] == ["streamlit", "run"] and seen["argv"][2].endswith("dashboard.py") and "--server.port" in seen["argv"] and "8800" in seen["argv"]


# ------------------------------------------------------------------------------------------ episodes in SQL
def _episodes_equal(a: pd.DataFrame, b: pd.DataFrame) -> None:
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), check_dtype=False)


def test_sql_episodes_equal_the_pandas_rule_on_the_sample(path):
    conn = q.connect_ro(path)
    sql = q.alert_episodes(conn, day=S.DAY)
    ref = q.alert_episodes_pandas(conn, day=S.DAY)
    assert len(sql) > 0
    _episodes_equal(sql, ref)
    for kw in ({"board": "HOSE"}, {"symbol": "AAA"}, {"metric": "obi3"}, {"gap_minutes": 1}, {"gap_minutes": 30}):
        _episodes_equal(q.alert_episodes(conn, day=S.DAY, **kw), q.alert_episodes_pandas(conn, day=S.DAY, **kw))
    conn.close()


def test_sql_episodes_equal_the_pandas_rule_on_edge_cases(tmp_path):
    p = tmp_path / "e.db"
    c = sqlite3.connect(p)
    c.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, minute TEXT, metric TEXT, value REAL, z REAL, severity TEXT, message TEXT)")
    c.execute("CREATE TABLE symbol_board (symbol TEXT PRIMARY KEY, board TEXT NOT NULL)")
    c.executemany("INSERT INTO symbol_board VALUES (?, ?)", [("AAA", "HOSE"), ("BBB", "HNX")])
    rows = [("AAA", "10:00", "volume", 2.0, "WATCH"), ("AAA", "10:05", "volume", -9.0, "ALERT"),     # exactly 5 minutes apart: one episode
            ("AAA", "10:11", "volume", 3.0, "WATCH"),                                               # 6 minutes after the last: a new episode
            ("AAA", "10:12", "volume", -3.0, "WATCH"),                                              # a tie in |z|: the earlier minute gives the peak
            ("AAA", "10:00", "obi3", 4.0, "WATCH"), ("BBB", "10:01", "volume", 5.0, "ALERT"), ("BBB", "10:30", "volume", 5.0, "WATCH"),
            ("AAA", "11:45", "spread_bps", 1.0, "WATCH")]
    c.executemany("INSERT INTO alerts (symbol, minute, metric, value, z, severity, message) VALUES (?, ?, ?, 1.0, ?, ?, 'm')",
                  [(s, f"2026-11-23T{m}:00+07:00", me, z, sev) for s, m, me, z, sev in rows])
    c.commit()
    c.close()
    conn = q.connect_ro(p)
    sql, ref = q.alert_episodes(conn, day=date(2026, 11, 23)), q.alert_episodes_pandas(conn, day=date(2026, 11, 23))
    _episodes_equal(sql, ref)
    a = sql[(sql.symbol == "AAA") & (sql.metric == "volume")].reset_index(drop=True)
    assert list(a["n_alerts"]) == [2, 2] and list(a["duration_minutes"]) == [6, 2] and list(a["peak_z"]) == [-9.0, 3.0] and list(a["peak_severity"]) == ["ALERT", "WATCH"]
    assert q.alert_episodes(conn, day=date(2026, 12, 1)).empty and list(q.alert_episodes(conn, day=date(2026, 12, 1)).columns) == q.EPISODE_COLUMNS
    conn.close()


# ------------------------------------------------------------------------------------------ charts after the first paint
def test_the_charts_of_the_ranking_page_are_drawn_by_a_deferred_fragment(path):
    from streamlit.testing.v1 import AppTest

    config.DB_PATH = Path(path)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    assert len(at.get("plotly_chart")) == 0                                              # first run: table, KPI cards and filters only
    html = "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))
    assert "ll-table" in html and "Đang vẽ biểu đồ" in "\n".join(c.value for c in at.caption)
    at.run()                                                                             # the fragment runs again by itself after a second; a plain rerun stands for it
    assert len(at.get("plotly_chart")) >= 2
