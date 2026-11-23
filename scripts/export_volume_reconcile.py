"""Export the volume reconciliation table (trade_tick sum vs securitiesSummary totalMatch, per day) to docs/validation/volume_reconcile.csv.

Read-only on the database. Usage: python scripts/export_volume_reconcile.py [--db PATH] [--out PATH]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics import validation  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default=str(config.DB_PATH))
    p.add_argument("--out", default=str(ROOT / "docs" / "validation" / "volume_reconcile.csv"))
    args = p.parse_args(argv)
    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    try:
        rows = validation.volume_reconcile_table(conn)
    finally:
        conn.close()
    out = validation.write_volume_reconcile_csv(rows, args.out)
    for r in rows:
        print(f"{r['day']}: {r['n_match']}/{r['n_total']} {r['note']}")
    print(f"written {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
