"""Delete every row of ONE trading date from the collector database, and nothing else. Dry-run unless --apply is given.

    python scripts/delete_day.py --date YYYY-MM-DD --db data/liquidity_lens.db            # dry-run: read-only, prints the counts
    python scripts/delete_day.py --date YYYY-MM-DD --db data/liquidity_lens.db --apply    # deletes, in one transaction

This cannot be undone: back the database up first and make sure no collector is running. Offline: it never reads credentials and
never touches the network. symbol_board holds no date and is not touched. The script refuses to do anything (exit 3) when the
date filter could be wrong: a table it does not know, a stamp that is not +07:00, or a row of which only one of its two stamps
(exchange time and receive time) is on the date. All tables are deleted in ONE transaction; the row counts are checked before the
commit and everything is rolled back (exit 1) on any error or mismatch. It does not VACUUM.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

# table -> the column that says which trading date a row belongs to (Asia/Ho_Chi_Minh text, so the date is its first 10 characters)
DATE_COLUMNS = {
    "raw_message": "received_at", "book_snapshot": "ts", "trade_tick": "ts", "session_flag": "ts", "market_ref": "trading_date",
    "collector_events": "ts", "metrics_1m": "minute", "alerts": "minute", "daily_summary": "trading_date",
}
UNDATED_TABLES = ("symbol_board", "sqlite_sequence")
DATE_SHAPE = "____-__-__"
STAMP_SHAPE = "____-__-__T__:__:__%+07:00"


class Refused(Exception):
    """The date filter cannot be trusted on this database: nothing is deleted."""


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]


def _totals(conn: sqlite3.Connection) -> dict[str, int]:
    return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in _tables(conn)}


def _bounds(day: date) -> tuple[str, str]:
    return day.isoformat(), (day + timedelta(days=1)).isoformat()


def rows_of_day(conn: sqlite3.Connection, day: date) -> dict[str, int]:
    """{table: rows of `day`} for every dated table of the database; raises Refused when the filter could be wrong."""
    present = _tables(conn)
    low, high = _bounds(day)
    problems: list[str] = []
    counts: dict[str, int] = {}
    for table in present:
        if table in UNDATED_TABLES:
            continue
        column = DATE_COLUMNS.get(table)
        columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]
        if column is None or column not in columns:
            problems.append(f"table {table}: no known date column")
            continue
        shape = DATE_SHAPE if column == "trading_date" else STAMP_SHAPE
        bad = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{column}" IS NULL OR "{column}" NOT LIKE ?', (shape,)).fetchone()[0]
        if bad:
            problems.append(f"table {table}: {bad} value(s) of {column} are not in the form {shape}")
        if column != "received_at" and "received_at" in columns:
            cross = conn.execute(
                f'SELECT COUNT(*) FROM "{table}" WHERE ("{column}" >= ? AND "{column}" < ?) <> (received_at >= ? AND received_at < ?)',
                (low, high, low, high)).fetchone()[0]
            if cross:
                problems.append(f"table {table}: {cross} row(s) have only one of {column} and received_at on {low}")
        counts[table] = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{column}" >= ? AND "{column}" < ?', (low, high)).fetchone()[0]
    if problems:
        raise Refused("; ".join(problems))
    return counts


def delete_day(conn: sqlite3.Connection, day: date) -> dict[str, int]:
    """Delete the rows of `day` in one transaction on a connection in autocommit mode (isolation_level=None). Returns the
    deleted counts. The write lock is taken before counting; the counts of every table are checked before the commit."""
    low, high = _bounds(day)
    conn.execute("BEGIN IMMEDIATE")
    try:
        counts = rows_of_day(conn, day)
        before = _totals(conn)
        for table in sorted(counts, key=list(DATE_COLUMNS).index):
            column = DATE_COLUMNS[table]
            conn.execute(f'DELETE FROM "{table}" WHERE "{column}" >= ? AND "{column}" < ?', (low, high))
        after = _totals(conn)
        left = {t: n for t, n in rows_of_day(conn, day).items() if n}
        wrong = {t: (before[t], after.get(t)) for t in before if after.get(t) != before[t] - counts.get(t, 0)}
        if left or wrong:
            raise RuntimeError(f"the counts do not match: rows of the day left {left or 'none'}; tables (before, after) {wrong or 'none'}")
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return counts


def _table_lines(counts: dict[str, int], totals: dict[str, int], head: str) -> list[str]:
    lines = [f"{'table':<18}{'column':<14}{head:>12}{'all rows':>12}"]
    lines += [f"{t:<18}{DATE_COLUMNS[t]:<14}{counts[t]:>12}{totals[t]:>12}" for t in sorted(counts, key=list(DATE_COLUMNS).index)]
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", required=True, help="trading date YYYY-MM-DD whose rows are removed")
    ap.add_argument("--db", required=True, help="SQLite path (no default: name the database on purpose)")
    ap.add_argument("--apply", action="store_true", help="really delete; without it nothing is changed")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        print(f"ERROR: --date must be YYYY-MM-DD, got {args.date!r}", file=sys.stderr)
        return 2
    try:
        day = date.fromisoformat(args.date)
    except ValueError:
        print(f"ERROR: --date is not a calendar date: {args.date!r}", file=sys.stderr)
        return 2
    path = Path(args.db)
    if not path.is_file():
        print(f"ERROR: database not found: {path} (nothing was created)", file=sys.stderr)
        return 2
    mode = "rw" if args.apply else "ro"
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode={mode}", uri=True, isolation_level=None)
    try:
        if not args.apply:
            counts = rows_of_day(conn, day)
            print(f"Rows of {day.isoformat()} in {path}")
            print("\n".join(_table_lines(counts, _totals(conn), "of the day")))
            print(f"dry-run: {sum(counts.values())} row(s) would be deleted; nothing was changed (use --apply to delete).")
            return 0
        counts = delete_day(conn, day)
        print(f"Rows of {day.isoformat()} deleted from {path}")
        print("\n".join(_table_lines(counts, _totals(conn), "deleted")))
        print(f"committed: {sum(counts.values())} row(s) deleted in one transaction. The file keeps its size until VACUUM.")
        return 0
    except Refused as exc:
        print(f"REFUSED, nothing was changed: {exc}", file=sys.stderr)
        return 3
    except (sqlite3.Error, RuntimeError) as exc:
        print(f"ERROR, rolled back, nothing was changed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
