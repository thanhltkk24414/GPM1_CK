"""Integrity check of metrics_1m.spread_ticks per board and session (read-only on the database).

    python scripts/check_spread_ticks.py [--db PATH] [--out docs/validation/spread_ticks_quality.csv] [--limit-pct 0.1]

Prints, per day and board: rows with spread_ticks, % not a whole number (tolerance 1e-6), % below 1, and the share equal to 1, 2, 3 and >= 4 ticks.
Exit code 4 and 20 example rows when a board has more than --limit-pct percent non-integer values (the tick table is then wrong for those symbols).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics import tick_check  # noqa: E402


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default=str(config.DB_PATH))
    p.add_argument("--out", default=str(ROOT / "docs" / "validation" / "spread_ticks_quality.csv"))
    p.add_argument("--limit-pct", type=float, default=0.1)
    args = p.parse_args(argv)
    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    try:
        table = tick_check.tick_quality(conn)
        examples = tick_check.non_integer_examples(conn, 20)
    finally:
        conn.close()
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    table.round(4).to_csv(args.out, index=False, encoding="utf-8-sig")
    print(table.round(3).to_string(index=False))
    over = tick_check.boards_over_limit(table, args.limit_pct)
    total = table.assign(bad=table["n"] * table["non_integer_pct"] / 100).groupby("board")[["bad", "n"]].sum()
    print("\nNon-integer share by board (all days):", {b: round(100 * r.bad / r.n, 4) for b, r in total.iterrows()})
    print(f"Boards over {args.limit_pct}%: {over or 'none'}")
    if over:
        print("\n20 examples (bid1, ask1 and mid derived from spread_abs, spread_bps, spread_ticks):")
        print(examples.round(2).to_string(index=False))
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
