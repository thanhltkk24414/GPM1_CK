"""Sensitivity of the volume z-score to the absolute floor of its divisor, for the standard and the robust method (read-only on the database).

    python scripts/volume_floor_sensitivity.py [--db PATH] [--days 2026-11-18,2026-11-23] [--out docs/validation/volume_floor_sensitivity.csv]

For every rule set: number of z-scores, p95 and p99 of |z|, largest |z|, bars with |z| > 50, the z of ACV at 14:59 on the last day and, with the thresholds p95/p99 of
the FIRST day (the calibration session) and the alert rules of config (ALERT in 2 consecutive minutes, 0.5 billion VND cumulative traded value): the number of
volume ALERTs and the number of symbols with a volume alert over all the listed days. Only the volume metric is counted here.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics.alerts import Alert, AlertRules, calibrate_threshold, finalize_alerts  # noqa: E402
from liquidity_lens.analytics.calibration import _cum_values  # noqa: E402
from liquidity_lens.finance.zscore import rolling_zscore  # noqa: E402

RULE_SETS = [("standard, không sàn (cũ)", "standard", 0.0, 0.0), ("standard, sàn rel 10%", "standard", 0.10, 0.0)] + \
    [("standard, rel 10% + abs " + f"{a:,}".replace(",", "."), "standard", 0.10, float(a)) for a in (100, 500, 1000, 2000)] + \
    [("vững, sàn rel 10%", "robust", 0.10, 0.0)] + [("vững, rel 10% + abs " + f"{a:,}".replace(",", "."), "robust", 0.10, float(a)) for a in (100, 500, 1000, 2000)]


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default=str(config.DB_PATH))
    p.add_argument("--days", default="2026-11-18,2026-11-23")
    p.add_argument("--out", default=str(ROOT / "docs" / "validation" / "volume_floor_sensitivity.csv"))
    args = p.parse_args(argv)
    days = args.days.split(",")
    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    df = pd.concat([pd.read_sql_query("SELECT symbol, minute, volume FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol, minute", conn, params=(d + "%",)) for d in days],
                   ignore_index=True)
    df["day"] = df["minute"].str[:10]
    df["ses"] = np.where(df["minute"].str[11:13].astype(int) < 12, "AM", "PM")
    groups = list(zip(df["symbol"], df["day"], df["ses"]))
    values = df["volume"].astype(float).tolist()
    cum = {d: _cum_values(conn, d, None) for d in days}
    rules = AlertRules.from_config()
    rows = []
    for label, method, rel, ab in RULE_SETS:
        z = pd.Series(rolling_zscore(values, 30, 15, groups, min_nonzero=config.VOLUME_MIN_NONZERO_BARS, method=method, sigma_floor_rel=rel, sigma_floor_abs=ab))
        a = z.abs().dropna()
        first = z[(df["day"] == days[0])].abs().dropna()
        watch, alert = calibrate_threshold(first.tolist(), config.ALERT_WATCH_PERCENTILE), calibrate_threshold(first.tolist(), config.ALERT_ALERT_PERCENTILE)
        found = []
        for i in np.flatnonzero(z.abs().fillna(0).to_numpy() >= watch):
            r = df.iloc[i]
            found.append(Alert(r["symbol"], datetime.fromisoformat(r["minute"]), "volume", float(r["volume"]), float(z.iloc[i]), "ALERT" if abs(z.iloc[i]) >= alert else "WATCH", ""))
        kept = []
        for d in days:
            kept += finalize_alerts([x for x in found if x.minute.strftime("%Y-%m-%d") == d], rules, cum[d])
        acv = z[(df["symbol"] == "ACV") & (df["minute"] == f"{days[-1]}T14:59:00+07:00")]
        rows.append({"rule set": label, "n z": len(a), "p95": round(a.quantile(0.95), 2), "p99": round(a.quantile(0.99), 2), "max |z|": round(float(a.max()), 1),
                     "bars |z|>50": int((a > 50).sum()), "ACV 14:59 z": round(float(acv.iloc[0]), 1) if len(acv) and pd.notna(acv.iloc[0]) else None,
                     "volume ALERT": sum(1 for x in kept if x.severity == "ALERT"), "symbols with a volume alert": len({x.symbol for x in kept})})
    out = pd.DataFrame(rows)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.out, index=False, encoding="utf-8-sig")
    print(out.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
