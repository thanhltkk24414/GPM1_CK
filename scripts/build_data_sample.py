"""Cut data_sample/ (a small SQLite database of REAL collected rows, 18-19 November 2026) from a collected database.

    python scripts/build_data_sample.py --db PATH [--out data_sample] [--days 2026-11-18,2026-11-19] [--max-mb 200]

Run it on a COPY of the database (the source is opened read-only and is not modified either way). Refuses to keep a sample over --max-mb.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from liquidity_lens.analytics import data_sample as ds


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", default="data_sample")
    ap.add_argument("--days", default="2026-11-18,2026-11-19")
    ap.add_argument("--max-mb", type=float, default=ds.MAX_BYTES / 1024 / 1024)
    ap.add_argument("--per-board", default="HOSE=14,HNX=13,UPCOM=13", help="symbols per board, e.g. HOSE=14,HNX=13,UPCOM=13")
    args = ap.parse_args(argv)
    if not Path(args.db).is_file():
        print(f"ERROR: database not found: {args.db} (nothing was created)", file=sys.stderr)
        return 2
    try:
        per_board = {k: int(v) for k, v in (kv.split("=") for kv in args.per_board.split(","))}
    except ValueError:
        print("ERROR: --per-board must look like HOSE=14,HNX=13,UPCOM=13", file=sys.stderr)
        return 2
    try:
        r = ds.build_data_sample(args.db, args.out, [d for d in args.days.split(",") if d], per_board, int(args.max_mb * 1024 * 1024))
    except ds.SampleTooLarge as exc:
        print(f"ERROR: {exc}; nothing was kept", file=sys.stderr)
        return 3
    print(f"{len(r.symbols)} mã ({r.by_board}), {r.size_bytes / 1024 / 1024:.1f} MB")
    for t, n in r.counts.items():
        print(f"  {t}: {n}")
    print("Mã: " + " ".join(r.symbols))
    return 0


if __name__ == "__main__":
    sys.exit(main())
