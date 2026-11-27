"""A database without raw frames (the full export: raw_message empty) still holds data: the status bar must not call it empty. "Has data" is
read from trade_tick, book_snapshot and metrics_1m. SAMPLE data (tests/fixtures/sample_db.py, invented symbols), not market data."""
import sqlite3
from datetime import datetime
from pathlib import Path

import pytest

from liquidity_lens import config
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from liquidity_lens.data.store import init_db
from tests.fixtures import sample_db as S

NO_DATA = "Chưa có dữ liệu trong cơ sở dữ liệu"
NOW = datetime(2026, 11, 22, 10, 0, tzinfo=config.TZ)
SCRIPT = str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py")


def _database(tmp_path, *emptied, name="s.db"):
    path = S.build_sample_db(tmp_path / name)
    conn = sqlite3.connect(path)
    for table in ("raw_message",) + emptied:
        conn.execute(f"DELETE FROM {table}")
    conn.commit()
    conn.close()
    return path


def _status(path, now=NOW):
    conn = q.connect_ro(path)
    try:
        return q.data_status(conn, now=now)
    finally:
        conn.close()


def test_a_database_without_raw_frames_has_data_and_a_last_update_time(tmp_path):
    path = _database(tmp_path)
    row = _status(path).iloc[0]
    assert bool(row["has_data"]) and row["frames_total"] == 0
    conn = sqlite3.connect(path)
    newest = max(conn.execute(f"SELECT MAX(received_at) FROM {t}").fetchone()[0] for t in ("trade_tick", "book_snapshot"))
    conn.close()
    assert row["last_received_at"] == datetime.fromisoformat(newest)


def test_the_last_update_is_the_newest_receive_time_not_the_last_stored_row(tmp_path):
    """data_sample is written symbol by symbol, so its last row is not the newest one."""
    path = _database(tmp_path)
    conn = sqlite3.connect(path)
    for table in ("trade_tick", "book_snapshot"):                                  # an early row stored last
        columns = ", ".join(r[1] for r in conn.execute(f"PRAGMA table_info({table})") if r[1] != "id")
        conn.execute(f"INSERT INTO {table} ({columns}) SELECT {columns} FROM {table} ORDER BY received_at LIMIT 1")
    conn.commit()
    newest = max(conn.execute(f"SELECT MAX(received_at) FROM {t}").fetchone()[0] for t in ("trade_tick", "book_snapshot"))
    last_rows = [conn.execute(f"SELECT received_at FROM {t} ORDER BY rowid DESC LIMIT 1").fetchone()[0] for t in ("trade_tick", "book_snapshot")]
    conn.close()
    assert max(last_rows) < newest
    assert _status(path).iloc[0]["last_received_at"] == datetime.fromisoformat(newest)


@pytest.mark.parametrize("day", [None, S.DAY, NOW.date()], ids=["no-day", "past-day", "today"])
def test_the_status_of_a_database_without_raw_frames_is_not_no_data(tmp_path, day):
    status = v.connection_status(_status(_database(tmp_path)), NOW, day=day)
    assert status.label != NO_DATA and status.level == "idle"                      # no live stream is claimed, lost or received
    assert "raw_message" in status.detail
    if day == S.DAY:
        assert status.label == f"Dữ liệu lịch sử · phiên {day:%d/%m/%Y}"
    else:
        assert status.label == "Dữ liệu đã thu · không có luồng trực tiếp"


@pytest.mark.parametrize("emptied", [("trade_tick", "book_snapshot"), ("book_snapshot", "metrics_1m"), ("trade_tick", "metrics_1m")],
                         ids=["only-minute-bars", "only-ticks", "only-snapshots"])
def test_any_one_of_the_three_content_tables_counts_as_data(tmp_path, emptied):
    status = _status(_database(tmp_path, *emptied))
    assert bool(status.iloc[0]["has_data"]) and v.connection_status(status, NOW).label != NO_DATA


def test_a_database_with_nothing_still_says_no_data(tmp_path):
    path = tmp_path / "empty.db"
    init_db(path).close()
    status = _status(path)
    assert not bool(status.iloc[0]["has_data"]) and v.connection_status(status, NOW).label == NO_DATA


def test_raw_frames_keep_the_live_states(tmp_path):
    path = S.build_sample_db(tmp_path / "live.db")
    row = _status(path).iloc[0]
    assert row["frames_total"] > 0 and bool(row["has_data"])
    newest = row["last_received_at"].to_pydatetime()
    assert v.connection_status(_status(path, newest), newest, day=newest.date()).label == "Đang nhận dữ liệu"


def _all_text(at):
    parts = [e.value for e in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.caption]
    parts += [getattr(e, "value", None) or e.proto.body for e in at.get("html")]
    return "\n".join(parts)


def _page(path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(config, "DB_PATH", path)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    return at


def test_the_dashboard_does_not_call_an_export_without_raw_frames_empty(tmp_path, monkeypatch):
    text = _all_text(_page(_database(tmp_path), monkeypatch))
    assert NO_DATA not in text and "chưa có dữ liệu. Chạy collector" not in text and "Dữ liệu lịch sử" in text


def test_ticks_without_minute_bars_ask_for_materialize_instead_of_claiming_an_empty_database(tmp_path, monkeypatch):
    at = _page(_database(tmp_path, "metrics_1m", "alerts"), monkeypatch)
    text = _all_text(at)
    assert NO_DATA not in text and "chưa có dữ liệu. Chạy collector" not in text
    assert any("chưa có chỉ số theo phút" in e.value and "materialize.py" in e.value for e in at.info)
