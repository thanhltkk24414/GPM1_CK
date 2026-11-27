"""scripts/export_full_db.py writes a full copy of the collected database WITHOUT the rows of raw_message, for distribution.

All databases below are SAMPLE data built for the tests, not market data.
"""
import hashlib
import importlib.util
import sqlite3
from pathlib import Path

import pytest

from liquidity_lens.analytics.materialize import ensure_metrics_columns
from liquidity_lens.analytics.reconcile import ensure_daily_summary
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_full_db.py"
STAMP = "2026-11-{d}T09:15:00.000+07:00"


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("export_full_db", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def src(tmp_path):
    path = tmp_path / "source.db"
    conn = init_db(path)
    ensure_metrics_columns(conn)
    ensure_daily_summary(conn)
    save_symbol_board(conn, {"AAA": "HOSE", "BBB": "HNX"})
    for d in ("19", "18"):                                   # inserted out of date order on purpose: the row order must be kept
        ts = STAMP.format(d=d)
        conn.execute("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, 'trade', '{}')", (ts,))
        conn.execute("INSERT INTO session_flag (board, ts, flag) VALUES ('HOSE', ?, 'LO')", (ts,))
        conn.execute("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES ('AAA', ?, 10, 1, 'B', 1, ?)", (ts, ts))
        conn.execute("INSERT INTO book_snapshot (symbol, ts, received_at, n_bids, n_asks, flags) VALUES ('AAA', ?, ?, 0, 0, '')", (ts, ts))
        conn.execute("INSERT INTO metrics_1m (symbol, minute, z_obi3) VALUES ('AAA', ?, 1.5)", (ts,))
        conn.execute("INSERT INTO alerts (id, symbol, minute, metric, severity, message) VALUES (?, 'AAA', ?, 'obi3', 'WATCH', 'sample')", (int(d) * 10, ts))
        conn.execute("INSERT INTO collector_events (ts, event) VALUES (?, 'CONNECT')", (ts,))
        conn.execute("INSERT INTO daily_summary (kind, code, trading_date, fetched_at, raw) VALUES ('symbol', 'AAA', ?, ?, '{}')", (f"2026-11-{d}", ts))
    conn.execute("INSERT INTO collector_events (ts, event) VALUES (?, 'COLLECTOR_START')", (STAMP.format(d="24"),))   # a day with events only
    conn.execute("DELETE FROM session_flag WHERE rowid = 1")                                                           # a hole in the rowids
    conn.execute("INSERT INTO session_flag (board, ts, flag) VALUES ('HNX', ?, 'LO')", (STAMP.format(d="19"),))
    conn.commit()
    conn.close()
    return path


def _dump(path):
    conn = sqlite3.connect(path)
    try:
        objects = conn.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name").fetchall()
        rows = {n: conn.execute(f"SELECT rowid, * FROM {n} ORDER BY rowid").fetchall() for t, n in objects if t == "table"}
        return objects, rows
    finally:
        conn.close()


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_everything_but_the_raw_rows_is_copied_and_the_source_is_untouched(tool, src, tmp_path, capsys):
    before = _sha(src)
    out = tmp_path / "dist" / "full.db"
    assert tool.main(["--db", str(src), "--out", str(out)]) == 0
    assert _sha(src) == before
    (objects_in, rows_in), (objects_out, rows_out) = _dump(src), _dump(out)
    assert objects_out == objects_in                                      # same tables and indexes, raw_message included
    assert rows_out["raw_message"] == [] and len(rows_in["raw_message"]) == 2
    for table, rows in rows_in.items():
        if table != "raw_message":
            assert rows_out[table] == rows, table                         # values and row order (rowid) unchanged
    check = sqlite3.connect(out)
    assert check.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    check.close()
    assert sorted(p.name for p in out.parent.iterdir()) == ["full.db"]    # one file: no -wal, -shm or partial left
    text = capsys.readouterr().out
    assert _sha(out) in text and str(out.stat().st_size) in text.replace(".", "").replace(",", "")
    assert "days with data: 2026-11-18, 2026-11-19" in text and "2026-11-24" in text.split("collector events only:")[1]
    counts = {line.split()[0]: line.split()[1:3] for line in text.splitlines() if line.startswith(("raw_message ", "trade_tick ", "collector_events "))}
    assert counts == {"raw_message": ["2", "0"], "trade_tick": ["2", "2"], "collector_events": ["3", "3"]}       # source rows, exported rows


def test_an_existing_target_or_a_bad_source_changes_nothing(tool, src, tmp_path):
    out = tmp_path / "full.db"
    out.write_bytes(b"keep me")
    assert tool.main(["--db", str(src), "--out", str(out)]) == 2
    assert out.read_bytes() == b"keep me"
    before = _sha(src)
    assert tool.main(["--db", str(src), "--out", str(src)]) == 2
    assert _sha(src) == before
    assert tool.main(["--db", str(tmp_path / "none.db"), "--out", str(tmp_path / "x.db")]) == 2
    assert not (tmp_path / "none.db").exists() and not (tmp_path / "x.db").exists()
    for argv in (["--db", str(src)], ["--out", str(tmp_path / "y.db")]):  # both paths are required
        with pytest.raises(SystemExit):
            tool.main(argv)


def test_a_failed_export_leaves_no_file(tool, src, tmp_path, monkeypatch, capsys):
    def boom(*_):
        raise sqlite3.OperationalError("disk I/O error (simulated after the rows were copied)")

    monkeypatch.setattr(tool, "_days", boom)
    out = tmp_path / "dist" / "full.db"
    assert tool.main(["--db", str(src), "--out", str(out)]) == 1
    assert "no file was left" in capsys.readouterr().err
    assert not out.parent.exists()                                        # neither the file, the partial file nor the folder made for them
