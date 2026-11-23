"""Before / after table of the alerts of two databases (read-only): number of alerts, episodes, ALERTs, symbols with an alert, the ten largest |z|, and one symbol.

    python scripts/compare_alerts.py --before OLD.db --after NEW.db [--symbol ACV] [--out docs/validation/task3_before_after]

An episode = alerts of the same symbol and metric at most 5 minutes apart (analytics.calibration.count_episodes). Used for Task 3 (robust z-score, persistence,
liquidity), but it compares any two databases.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens.analytics.calibration import count_episodes  # noqa: E402


def summary(path: str) -> pd.DataFrame:
    conn = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        a = pd.read_sql_query("SELECT symbol, minute, metric, severity, z FROM alerts", conn)
        thr = {}
    finally:
        conn.close()
    a["day"] = a["minute"].str[:10]
    rows = []
    for day, g in a.groupby("day"):
        rows.append({"day": day, "alerts": len(g), "episodes": count_episodes(zip(g["symbol"], g["metric"], g["minute"])), "ALERT": int((g["severity"] == "ALERT").sum()),
                     "WATCH": int((g["severity"] == "WATCH").sum()), "symbols_with_alert": int(g["symbol"].nunique()), "max_abs_z": float(g["z"].abs().max())})
    return pd.DataFrame(rows)


def top_z(path: str, day: str, n: int = 10) -> pd.DataFrame:
    conn = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        a = pd.read_sql_query("SELECT symbol, minute, metric, value, z, severity FROM alerts WHERE minute LIKE ?", conn, params=(day + "%",))
    finally:
        conn.close()
    a["abs_z"] = a["z"].abs()
    return a.sort_values("abs_z", ascending=False).head(n).drop(columns="abs_z").reset_index(drop=True)


def symbol_rows(path: str, day: str, symbol: str) -> pd.DataFrame:
    conn = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    try:
        return pd.read_sql_query("SELECT minute, metric, value, z, severity FROM alerts WHERE symbol = ? AND minute LIKE ? ORDER BY ABS(z) DESC LIMIT 8", conn,
                                 params=(symbol, day + "%"))
    finally:
        conn.close()


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--before", required=True)
    p.add_argument("--after", required=True)
    p.add_argument("--symbol", default="ACV")
    p.add_argument("--day", default="2026-11-23", help="day of the top-10 and the symbol listing")
    p.add_argument("--out", default=str(ROOT / "docs" / "validation" / "task3_before_after"))
    args = p.parse_args(argv)
    before, after = summary(args.before), summary(args.after)
    both = before.merge(after, on="day", how="outer", suffixes=("_before", "_after"))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 220)
    print(both.round(1).to_string(index=False))
    both.round(3).to_csv(str(out) + "_summary.csv", index=False, encoding="utf-8-sig")
    tb, ta = top_z(args.before, args.day), top_z(args.after, args.day)
    print(f"\nTop 10 |z| of {args.day} BEFORE:\n{tb.round(2).to_string(index=False)}\n\nTop 10 |z| of {args.day} AFTER:\n{ta.round(2).to_string(index=False)}")
    pd.concat([tb.assign(version="before"), ta.assign(version="after")]).round(3).to_csv(str(out) + "_top10.csv", index=False, encoding="utf-8-sig")
    sb, sa = symbol_rows(args.before, args.day, args.symbol), symbol_rows(args.after, args.day, args.symbol)
    print(f"\n{args.symbol} {args.day} BEFORE:\n{sb.round(2).to_string(index=False)}\n\n{args.symbol} {args.day} AFTER:\n{sa.round(2).to_string(index=False)}")
    pd.concat([sb.assign(version="before"), sa.assign(version="after")]).round(3).to_csv(str(out) + f"_{args.symbol}.csv", index=False, encoding="utf-8-sig")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
