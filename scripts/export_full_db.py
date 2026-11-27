"""Write a full copy of the collected database WITHOUT the rows of raw_message (the raw frames, by far the largest table), for distribution.

    python scripts/export_full_db.py --db SOURCE.db --out TARGET.db

Run it on a COPY of the main database (the source is opened read-only in any case). Every table, index and row is copied unchanged and
in the same row order; raw_message exists with the same columns but holds no row, so the program and the dashboard run on the file.
The target must not exist. On any error nothing is left behind. Offline: it reads no credential, sends nothing and uploads nothing;
it prints the size and the SHA-256 of the file, the row counts and the days that have data.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sqlite3
import sys
from pathlib import Path

EMPTIED = "raw_message"
DATA_DAY_COLUMNS = (("trade_tick", "ts"), ("book_snapshot", "ts"), ("metrics_1m", "minute"))     # a day "has data" when one of these has it
EVENT_COLUMN = ("collector_events", "ts")


def _names(conn: sqlite3.Connection, schema: str, kind: str = "table") -> list[str]:
    return [r[0] for r in conn.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = ? AND name NOT LIKE 'sqlite_%' ORDER BY name", (kind,))]


def _copy_columns(conn: sqlite3.Connection, table: str) -> str:
    info = conn.execute(f'PRAGMA src.table_info("{table}")').fetchall()
    key = [r for r in info if r[5]]
    columns = [f'"{r[1]}"' for r in info]
    if not (len(key) == 1 and str(key[0][2]).upper() == "INTEGER"):      # no INTEGER PRIMARY KEY: carry the rowid, queries order by it
        columns = ["rowid", *columns]
    return ", ".join(columns)


def _days(conn: sqlite3.Connection, table: str, column: str) -> set[str]:
    if table not in _names(conn, "main"):
        return set()
    return {r[0] for r in conn.execute(f'SELECT DISTINCT substr("{column}", 1, 10) FROM main."{table}"')}


def export(source: Path, target: Path) -> dict:
    """Build `target` from `source`. Returns {"counts": {table: (source rows, exported rows)}, "data_days": [...], "event_only_days": [...]}."""
    partial = target.with_name(target.name + ".partial")
    made_dir = not target.parent.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    done = False
    conn = sqlite3.connect(partial.resolve().as_uri(), uri=True, isolation_level=None)
    try:
        conn.execute("PRAGMA journal_mode=DELETE")                      # one file to hand out
        conn.execute("ATTACH DATABASE ? AS src", (f"{source.resolve().as_uri()}?mode=ro",))
        schema = conn.execute("SELECT type, name, sql FROM src.sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
                              "ORDER BY type <> 'table', type <> 'index', name").fetchall()
        conn.execute("BEGIN")
        for kind, _name, sql in schema:
            if kind == "table":
                conn.execute(sql)
        for table in _names(conn, "src"):
            if table != EMPTIED:
                columns = _copy_columns(conn, table)
                conn.execute(f'INSERT INTO main."{table}" ({columns}) SELECT {columns} FROM src."{table}" ORDER BY rowid')
        for kind, _name, sql in schema:                                  # indexes (and any view or trigger) after the rows
            if kind != "table":
                conn.execute(sql)
        conn.execute("COMMIT")
        counts = {t: (conn.execute(f'SELECT COUNT(*) FROM src."{t}"').fetchone()[0], conn.execute(f'SELECT COUNT(*) FROM main."{t}"').fetchone()[0])
                  for t in _names(conn, "src")}
        wrong = {t: c for t, c in counts.items() if c[1] != (0 if t == EMPTIED else c[0])}
        if wrong:
            raise RuntimeError(f"row counts differ from the source: {wrong}")
        data_days = sorted(set().union(*(_days(conn, t, c) for t, c in DATA_DAY_COLUMNS)))
        event_only = sorted(_days(conn, *EVENT_COLUMN) - set(data_days))
        conn.execute("DETACH DATABASE src")
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"integrity_check of the export: {check}")
        done = True
    finally:
        conn.close()
        if not done:
            partial.unlink(missing_ok=True)
            if made_dir and not any(target.parent.iterdir()):
                target.parent.rmdir()
    os.replace(partial, target)
    return {"counts": counts, "data_days": data_days, "event_only_days": event_only}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True, help="source database (opened read-only); use a copy of the main database")
    ap.add_argument("--out", required=True, help="file to create; it must not exist")
    args = ap.parse_args(argv)
    source, target = Path(args.db), Path(args.out)
    if not source.is_file():
        print(f"ERROR: database not found: {source} (nothing was created)", file=sys.stderr)
        return 2
    if target.exists() or target.with_name(target.name + ".partial").exists() or target.resolve() == source.resolve():
        print(f"ERROR: the target (or its .partial file) already exists or is the source: {target}; nothing was changed", file=sys.stderr)
        return 2
    try:
        result = export(source, target)
    except (sqlite3.Error, RuntimeError, OSError) as exc:
        print(f"ERROR: export failed, no file was left: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    print(f"file: {target.resolve()}")
    print(f"bytes: {target.stat().st_size}  ({target.stat().st_size / 1024 / 1024:.1f} MB)")
    print(f"SHA-256: {sha256_of(target)}")
    print(f"{'table':<20}{'source rows':>14}{'exported':>14}")
    for table, (n_source, n_export) in result["counts"].items():
        print(f"{table:<20}{n_source:>14}{n_export:>14}")
    print(f"days with data: {', '.join(result['data_days']) or '(none)'}")
    print(f"days with collector events only: {', '.join(result['event_only_days']) or '(none)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
