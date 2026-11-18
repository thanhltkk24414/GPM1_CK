"""Read-only query layer. The database is built from tests/fixtures/sample_db.py: SAMPLE DATA with invented symbols."""
import sqlite3
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from liquidity_lens.app import queries as q
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db
from tests.fixtures import sample_db as S

OTHER_DAY = date(2026, 11, 19)


@pytest.fixture(scope="module")
def db_path(tmp_path_factory):
    return S.build_sample_db(tmp_path_factory.mktemp("q") / "sample.db")


@pytest.fixture
def conn(db_path):
    c = q.connect_ro(db_path)
    yield c
    c.close()


def _assert_typed_empty(df, columns):
    assert isinstance(df, pd.DataFrame) and df.empty
    assert list(df.columns) == list(columns)


def _tz(h, m, s=0):
    return datetime(2026, 11, 18, h, m, s, tzinfo=TZ)


# ------------------------------------------------------------------------------------------ connection
def test_connection_is_read_only(conn):
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM alerts")


def test_missing_database_raises_clear_error_and_creates_nothing(tmp_path):
    with pytest.raises(q.DatabaseUnavailable):
        q.connect_ro(tmp_path / "nope.db")
    assert not (tmp_path / "nope.db").exists()


def test_not_a_database_raises_clear_error(tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_text("this is not sqlite" * 100)
    with pytest.raises(q.DatabaseUnavailable):
        c = q.connect_ro(bad)
        q.available_days(c)


# ------------------------------------------------------------------------------------------ filters
def test_available_days_and_symbols(conn):
    days = q.available_days(conn)
    assert list(days.columns) == ["day"] and list(days["day"]) == [S.DAY]
    syms = q.list_symbols(conn, S.DAY)
    assert set(syms["symbol"]) == {"AAA", "HHH", "UUU"}                 # symbols with bars; QQQ is unmapped, no bars
    assert dict(zip(syms["symbol"], syms["board"]))["HHH"] == "HNX"
    assert q.list_symbols(conn, S.DAY, board="HNX")["symbol"].tolist() == ["HHH"]
    _assert_typed_empty(q.list_symbols(conn, OTHER_DAY), q.SYMBOL_COLUMNS)


# ------------------------------------------------------------------------------------------ (a) ranking
def test_ranking_values_and_order(conn):
    r = q.liquidity_ranking(conn, S.DAY)
    assert list(r.columns) == q.RANKING_COLUMNS
    row = r[r.symbol == "AAA"].iloc[0]
    assert row.board == "HOSE"
    assert row.spread_bps_median == pytest.approx(100 / 20900 * 10000)
    assert row.depth_ask3_median == 600
    assert row.n_bars > 20
    assert row.volume_total > S.VOLUME_SPIKE_QTY            # the spike minute is included
    assert r["rank"].tolist() == list(range(1, len(r) + 1))
    assert r["spread_bps_median"].is_monotonic_increasing    # key: spread ascending, then depth descending


def test_ranking_board_filter_and_unmapped_symbol(conn):
    assert set(q.liquidity_ranking(conn, S.DAY, board="HNX")["symbol"]) == {"HHH"}
    # QQQ is not in symbol_board: it has no bars, so it never appears (no guess)
    assert "QQQ" not in set(q.liquidity_ranking(conn, S.DAY)["symbol"])


def test_ranking_empty_is_typed(conn):
    _assert_typed_empty(q.liquidity_ranking(conn, OTHER_DAY), q.RANKING_COLUMNS)
    _assert_typed_empty(q.liquidity_ranking(conn, S.DAY, board="DER"), q.RANKING_COLUMNS)
    empty = q.liquidity_ranking(conn, OTHER_DAY)
    assert empty["n_bars"].dtype.kind == "i" and empty["spread_bps_median"].dtype.kind == "f"


# ------------------------------------------------------------------------------------------ (b) series
def test_symbol_series(conn):
    s = q.symbol_series(conn, "AAA", S.DAY)
    assert list(s.columns) == q.SERIES_COLUMNS
    assert s["minute"].is_monotonic_increasing
    assert str(s["minute"].dt.tz) == "Asia/Ho_Chi_Minh"
    assert s["minute"].iloc[0].strftime("%H:%M") == "09:15"            # HOSE bars start at LO, not ATO
    assert set(s["session_flag"]) == {"LO"}
    spike = s[s["minute"].dt.strftime("%H:%M") == S.VOLUME_SPIKE_MINUTE].iloc[0]
    assert spike.volume == S.VOLUME_SPIKE_QTY
    assert s["spread_bps"].notna().all()


def test_symbol_series_hnx_starts_at_0905(conn):
    s = q.symbol_series(conn, "HHH", S.DAY)
    assert s["minute"].iloc[0].strftime("%H:%M") == "09:05"            # HNX is in LO from 09:00


def test_symbol_series_empty_is_typed(conn):
    _assert_typed_empty(q.symbol_series(conn, "ZZZ", S.DAY), q.SERIES_COLUMNS)
    _assert_typed_empty(q.symbol_series(conn, "AAA", OTHER_DAY), q.SERIES_COLUMNS)


# ------------------------------------------------------------------------------------------ (c) book
def test_book_at_returns_latest_snapshot_not_after_time(conn):
    b = q.book_at(conn, "AAA", _tz(9, 30, 40))
    assert list(b.columns) == q.BOOK_COLUMNS
    assert b["level"].tolist() == [1, 2, 3]
    assert b["bid_price"].tolist() == [20850, 20800, 20750]
    assert b["ask_price"].tolist() == [20950, 21000, 21050]
    assert b["ask_qty"].tolist() == [100, 200, 300]
    assert b["bid_qty"].iloc[0] == 100 + 10 * ((30 - 5) % 5)          # minute index 25 -> pattern value
    assert b["snapshot_ts"].iloc[0] == pd.Timestamp(_tz(9, 30, 10))   # ts of the quote, not the time asked for


def test_book_at_before_first_snapshot_is_empty(conn):
    _assert_typed_empty(q.book_at(conn, "AAA", _tz(9, 0, 0)), q.BOOK_COLUMNS)
    _assert_typed_empty(q.book_at(conn, "ZZZ", _tz(9, 30, 0)), q.BOOK_COLUMNS)


def test_book_at_uses_effective_flag_of_the_symbols_board_not_the_stored_column(conn):
    # The collector stamped every snapshot with the HOSE flag, which is ATO at 09:05:10 ...
    stored = conn.execute(
        "SELECT session_flag FROM book_snapshot WHERE symbol='HHH' AND ts LIKE '%09:05:10%'"
    ).fetchone()
    assert stored[0] == "ATO"
    # ... but HHH is on HNX, which is in LO since 09:00:00.
    assert q.book_at(conn, "HHH", _tz(9, 5, 30))["session_flag"].iloc[0] == "LO"
    assert q.book_at(conn, "UUU", _tz(9, 5, 30))["session_flag"].iloc[0] == "LO"
    assert q.book_at(conn, "AAA", _tz(9, 5, 30))["session_flag"].iloc[0] == "ATO"


def test_book_at_unmapped_symbol_has_no_flag(conn):
    b = q.book_at(conn, "QQQ", _tz(9, 30, 30))
    assert len(b) == 3 and b["session_flag"].isna().all()


# ------------------------------------------------------------------------------------------ (d) alerts
def test_alerts_list(conn):
    a = q.alerts_list(conn, day=S.DAY)
    assert list(a.columns) == q.ALERT_COLUMNS
    assert {"obi3", "volume"} <= set(a["metric"])
    aaa = a[a.symbol == "AAA"]
    assert ((aaa.metric == "obi3") & (aaa.minute.dt.strftime("%H:%M") == S.OBI_SPIKE_MINUTE)).any()
    assert ((aaa.metric == "volume") & (aaa.minute.dt.strftime("%H:%M") == S.VOLUME_SPIKE_MINUTE)).any()
    assert (a.loc[a.symbol == "AAA", "board"] == "HOSE").all()
    assert a["severity"].isin(["WATCH", "ALERT"]).all()


def test_alerts_filters(conn):
    assert set(q.alerts_list(conn, day=S.DAY, symbol="AAA")["symbol"]) == {"AAA"}
    assert set(q.alerts_list(conn, day=S.DAY, board="HNX")["board"]) <= {"HNX"}
    assert set(q.alerts_list(conn, day=S.DAY, metric="volume")["metric"]) == {"volume"}
    _assert_typed_empty(q.alerts_list(conn, day=OTHER_DAY), q.ALERT_COLUMNS)
    _assert_typed_empty(q.alerts_list(conn, day=S.DAY, symbol="ZZZ"), q.ALERT_COLUMNS)


# ------------------------------------------------------------------------------------------ (e) status
def test_data_status(conn):
    last = datetime(2026, 11, 18, 9, 59, 20, 300000, tzinfo=TZ)        # last trade of the fixture
    now = last + timedelta(seconds=90)
    st = q.data_status(conn, now=now, window_minutes=5)
    assert list(st.columns) == q.STATUS_COLUMNS and len(st) == 1
    row = st.iloc[0]
    assert row.last_received_at == pd.Timestamp(last)
    assert row.age_seconds == pytest.approx(90, abs=1)
    assert 0 < row.frames_recent < row.frames_total
    assert row.frames_total == conn.execute("SELECT COUNT(*) FROM raw_message").fetchone()[0]
    assert row.frames_recent == conn.execute(
        "SELECT COUNT(*) FROM raw_message WHERE received_at >= ?",
        ((now - timedelta(minutes=5)).isoformat(timespec="milliseconds"),),
    ).fetchone()[0]


def test_data_status_on_empty_database_does_not_raise(tmp_path):
    path = tmp_path / "empty.db"
    init_db(path).close()
    c = q.connect_ro(path)
    st = q.data_status(c, now=_tz(10, 0))
    assert len(st) == 1 and pd.isna(st.iloc[0].last_received_at) and st.iloc[0].frames_total == 0
    assert pd.isna(st.iloc[0].age_seconds)
    c.close()


# ------------------------------------------------------------------------------------------ degenerate databases
def test_every_function_survives_a_database_without_tables(tmp_path):
    path = tmp_path / "bare.db"
    sqlite3.connect(path).close()
    c = q.connect_ro(path)
    _assert_typed_empty(q.available_days(c), ["day"])
    _assert_typed_empty(q.list_symbols(c, S.DAY), q.SYMBOL_COLUMNS)
    _assert_typed_empty(q.liquidity_ranking(c, S.DAY), q.RANKING_COLUMNS)
    _assert_typed_empty(q.symbol_series(c, "AAA", S.DAY), q.SERIES_COLUMNS)
    _assert_typed_empty(q.book_at(c, "AAA", _tz(9, 30)), q.BOOK_COLUMNS)
    _assert_typed_empty(q.alerts_list(c, day=S.DAY), q.ALERT_COLUMNS)
    assert len(q.data_status(c, now=_tz(10, 0))) == 1
    c.close()


def test_legacy_database_without_symbol_board_treats_every_symbol_as_hose(tmp_path):
    path = tmp_path / "legacy.db"
    S.build_sample_db(path)
    w = sqlite3.connect(path)
    w.execute("DROP TABLE symbol_board")
    w.commit()
    w.close()
    c = q.connect_ro(path)
    assert set(q.list_symbols(c, S.DAY)["board"]) == {"HOSE"}
    c.close()
