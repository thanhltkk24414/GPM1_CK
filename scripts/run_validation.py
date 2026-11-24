"""Write the data validation report (docs/validation/: CSV files and validation_summary.md) from the collected database. Read-only on the database.

    python scripts/run_validation.py [--db PATH] [--out docs/validation] [--run-tests] [--force]

Heavy (a few minutes on the full database), so it refuses to run during a trading day, between the open (09:00) and the close (15:00), unless --force is given (a market holiday is allowed). --run-tests also
runs the whole pytest suite and records its result line. The dashboard page "Kiểm chứng dữ liệu" reads the files this script writes.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics import validation_report as vr  # noqa: E402
from liquidity_lens.app import view_logic  # noqa: E402


def main(argv=None, now: datetime | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default=str(config.DB_PATH))
    p.add_argument("--out", default=str(vr.REPORT_DIR))
    p.add_argument("--run-tests", action="store_true")
    p.add_argument("--force", action="store_true", help="run during trading hours too")
    args = p.parse_args(argv)
    now = now or datetime.now(config.TZ)
    if view_logic.market_phase(now) in ("trading", "lunch") and not args.force:
        print(f"Refusing to run at {now:%H:%M} on a trading day (09:00-15:00): the report scans the whole database. Run it after 15:00 or pass --force.", file=sys.stderr)
        return 2
    if not Path(args.db).is_file():
        print(f"database not found: {args.db}", file=sys.stderr)
        return 2
    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        written = vr.run_all(conn, Path(args.out), ROOT, run_tests=args.run_tests, db_path=args.db, now=now)
    finally:
        conn.close()
    for name, path in written.items():
        print(f"{name:18} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
