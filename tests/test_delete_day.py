"""scripts/delete_day.py removes every row of ONE trading date and nothing else; dry-run is the default.

All databases below are SAMPLE data built for the tests, not market data.
"""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

from liquidity_lens.analytics.materialize import ensure_metrics_columns
from liquidity_lens.analytics.reconcile import ensure_daily_summary
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "delete_day.py"
DAY = "2026-03-10"
DATED = ("raw_message", "market_ref", "session_flag", "trade_tick", "book_snapshot", "metrics_1m", "alerts", "collector_events", "daily_summary")
# the first and last millisecond of the day (deleted) and of its neighbours (kept)
STAMPS = ("2026-03-09T09:15:00.000+07:00", "2026-03-09T23:59:59.999+07:00", "2026-03-10T00:00:00.000+07:00", "2026-03-10T09:15:00.000+07:00",
          "2026-03-10T23:59:59.999+07:00", "2026-03-11T00:00:00.000+07:00")
DATES = ("2026-03-09", "2026-03-10", "2026-03-11")


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("delete_day", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tick(conn, ts, received_at, symbol="AAA"):
    conn.execute("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES (?, ?, 10000, 100, 'B', 100, ?)",
                 (symbol, ts, received_at))


def _book(conn, ts, received_at, symbol="AAA"):
    conn.execute("INSERT INTO book_snapshot (symbol, ts, received_at, n_bids, n_asks, flags) VALUES (?, ?, ?, 0, 0, '')", (symbol, ts, received_at))


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "sample.db"
    conn = init_db(path)
    ensure_metrics_columns(conn)
    ensure_daily_summary(conn)
    save_symbol_board(conn, {"AAA": "HOSE", "BBB": "HNX"})
    for ts in STAMPS:
        conn.execute("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, 'trade', '{}')", (ts,))
        conn.execute("INSERT INTO session_flag (board, ts, flag) VALUES ('HOSE', ?, 'LO')", (ts,))
        conn.execute("INSERT INTO collector_events (ts, event, detail) VALUES (?, 'CONNECT', NULL)", (ts,))
        conn.execute("INSERT INTO metrics_1m (symbol, minute) VALUES ('AAA', ?)", (ts,))
        conn.execute("INSERT INTO alerts (symbol, minute, metric, severity, message) VALUES ('AAA', ?, 'obi3', 'WATCH', 'sample')", (ts,))
        _tick(conn, ts, ts)
        _book(conn, ts, ts)
    for d in DATES:
        conn.execute("INSERT INTO market_ref (trading_date, symbol) VALUES (?, 'AAA')", (d,))
        conn.execute("INSERT INTO daily_summary (kind, code, trading_date, fetched_at, raw) VALUES ('symbol', 'AAA', ?, ?, '{}')", (d, d + "T18:00:00+07:00"))
    conn.commit()
    conn.close()
    return path


def _dump(path):
    conn = sqlite3.connect(path)
    try:
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in names}
    finally:
        conn.close()


def _columns(path, table):
    conn = sqlite3.connect(path)
    try:
        return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
    finally:
        conn.close()


def _sql(path, *statements):
    conn = sqlite3.connect(path)
    try:
        for s in statements:
            conn.execute(s)
        conn.commit()
    finally:
        conn.close()


def test_dry_run_is_the_default_and_changes_nothing(tool, db, capsys):
    before_bytes, before = db.read_bytes(), _dump(db)
    assert tool.main(["--date", DAY, "--db", str(db)]) == 0
    assert db.read_bytes() == before_bytes and _dump(db) == before
    out = capsys.readouterr().out
    assert "dry-run" in out
    lines = {line.split()[0]: line.split() for line in out.splitlines() if line.split() and line.split()[0] in DATED}
    assert set(lines) == set(DATED)
    assert lines["trade_tick"][1:4] == ["ts", "3", "6"]                     # column, rows of the day, all rows
    assert lines["daily_summary"][1:4] == ["trading_date", "1", "3"]


def test_apply_deletes_exactly_the_day_and_nothing_else(tool, db):
    before = _dump(db)
    assert tool.main(["--date", DAY, "--db", str(db), "--apply"]) == 0
    after = _dump(db)
    column = {"raw_message": "received_at", "metrics_1m": "minute", "alerts": "minute", "market_ref": "trading_date", "daily_summary": "trading_date"}
    for table in DATED:
        i = _columns(db, table).index(column.get(table, "ts"))
        expected = [row for row in before[table] if not row[i].startswith(DAY)]
        assert len(expected) < len(before[table])                           # the sample really held rows of the day
        assert after[table] == expected
    assert after["symbol_board"] == before["symbol_board"] and len(after["symbol_board"]) == 2
    assert tool.main(["--date", DAY, "--db", str(db), "--apply"]) == 0     # running it again finds nothing and is harmless
    assert _dump(db) == after


@pytest.mark.parametrize("spoil", [
    pytest.param(lambda c: _tick(c, "2026-03-10T09:00:00.000+07:00", "2026-03-09T09:00:00.000+07:00"), id="tick-of-the-day-received-another-day"),
    pytest.param(lambda c: _book(c, "2026-03-09T14:00:00.000+07:00", "2026-03-10T08:00:00.000+07:00"), id="book-of-another-day-received-on-the-day"),
    pytest.param(lambda c: c.execute("INSERT INTO collector_events (ts, event) VALUES ('2026-03-09T20:00:00.000+00:00', 'CONNECT')"), id="not-plus-07"),
    pytest.param(lambda c: (c.execute("CREATE TABLE notes (written TEXT)"), c.execute("INSERT INTO notes VALUES ('2026-03-10')")), id="unknown-table"),
])
def test_refuses_when_the_filter_could_be_wrong(tool, db, capsys, spoil):
    conn = sqlite3.connect(db)
    spoil(conn)
    conn.commit()
    conn.close()
    before = _dump(db)
    for extra in ([], ["--apply"]):
        assert tool.main(["--date", DAY, "--db", str(db), *extra]) == 3
        assert "REFUSED" in capsys.readouterr().err
    assert _dump(db) == before


def test_a_failure_in_the_middle_rolls_every_table_back(tool, db, capsys):
    _sql(db, "CREATE TRIGGER boom BEFORE DELETE ON trade_tick BEGIN SELECT RAISE(ABORT, 'boom'); END")
    before = _dump(db)
    assert tool.main(["--date", DAY, "--db", str(db), "--apply"]) == 1
    assert "rolled back" in capsys.readouterr().err
    assert _dump(db) == before


def test_a_side_effect_on_another_day_rolls_back(tool, db, capsys):
    _sql(db, "CREATE TRIGGER wide AFTER DELETE ON alerts BEGIN DELETE FROM session_flag; END")
    before = _dump(db)
    assert tool.main(["--date", DAY, "--db", str(db), "--apply"]) == 1
    assert "rolled back" in capsys.readouterr().err
    assert _dump(db) == before


def test_bad_input_touches_nothing(tool, db, tmp_path):
    missing = tmp_path / "nothing.db"
    assert tool.main(["--date", DAY, "--db", str(missing), "--apply"]) == 2
    assert not missing.exists()
    before = _dump(db)
    for bad in ("10/03/2026", "2026-03", "2026-03-%"):
        assert tool.main(["--date", bad, "--db", str(db), "--apply"]) == 2
    assert _dump(db) == before
    with pytest.raises(SystemExit):
        tool.main(["--db", str(db), "--apply"])                             # --date is required: no default day
    with pytest.raises(SystemExit):
        tool.main(["--date", DAY, "--apply"])                               # --db is required: no default database
