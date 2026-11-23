"""Sensitivity of the spread_bps z-score to its divisor floor in price steps (read-only on the database).

    python scripts/spread_floor_sensitivity.py [--db PATH] [--days 2026-11-18,2026-11-23] [--out docs/validation/spread_floor_sensitivity.csv]

Rule sets: "p10" = the earlier floor (relative 10% and an absolute 0.01508 bps); k = 0.5, 1, 2 = sigma_eff = max(sigma, 10% |mean|, k x tick_bps) with
tick_bps = tick_size(mid, board) / mid x 10^4 of the bar. The mid of a bar is DERIVED here from spread_abs and spread_bps (the bar does not store it); materialize uses
the book itself. Thresholds p95/p99 are those of the FIRST day (calibration session); alerts follow the rules of config (ALERT in 2 consecutive minutes, 0.5 billion
VND cumulative traded value). Only spread_bps is counted. For each day: spread ALERTs, symbols with a spread alert (WATCH or ALERT), largest |z|; and the two cases
SIP 14:19 and ACV 14:59 of the last day.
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
from liquidity_lens.finance.metrics import tick_size  # noqa: E402
from liquidity_lens.finance.zscore import rolling_zscore  # noqa: E402

CASES = (("SIP", "14:19"), ("ACV", "14:59"))
OLD_ABS = 0.01508


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default=str(config.DB_PATH))
    p.add_argument("--days", default="2026-11-18,2026-11-23")
    p.add_argument("--out", default=str(ROOT / "docs" / "validation" / "spread_floor_sensitivity.csv"))
    args = p.parse_args(argv)
    days = args.days.split(",")
    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    board = dict(conn.execute("SELECT symbol, board FROM symbol_board").fetchall())
    df = pd.concat([pd.read_sql_query("SELECT symbol, minute, spread_abs, spread_bps FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol, minute", conn, params=(d + "%",)) for d in days],
                   ignore_index=True)
    df["day"] = df["minute"].str[:10]
    df["ses"] = np.where(df["minute"].str[11:13].astype(int) < 12, "AM", "PM")
    mid = (df["spread_abs"] / df["spread_bps"] * 10_000).where(df["spread_bps"] > 0)
    tick = [tick_size(m, board.get(s), s) if pd.notna(m) else None for m, s in zip(mid, df["symbol"])]
    tick_bps = [t / m * 10_000 if t and pd.notna(m) else None for t, m in zip(tick, mid)]
    groups = list(zip(df["symbol"], df["day"], df["ses"]))
    values = [None if pd.isna(x) else float(x) for x in df["spread_bps"]]
    cum = {d: _cum_values(conn, d, None) for d in days}
    rules = AlertRules.from_config()
    rows = []
    for label, kw in (("p10 (trước): 10% + 0,01508 bps", dict(sigma_floor_abs=OLD_ABS)), ("k = 0,5", dict(k=0.5)), ("k = 1", dict(k=1.0)), ("k = 2", dict(k=2.0))):
        k = kw.pop("k", None)
        seq = [k * t if (k is not None and t) else None for t in tick_bps] if k is not None else None
        z = pd.Series(rolling_zscore(values, 30, 15, groups, sigma_floor_rel=config.SPREAD_SIGMA_FLOOR_REL, sigma_floor_abs_seq=seq, **kw), dtype="float64")
        first = z[df["day"] == days[0]].abs().dropna()
        watch, alert = calibrate_threshold(first.tolist(), config.ALERT_WATCH_PERCENTILE), calibrate_threshold(first.tolist(), config.ALERT_ALERT_PERCENTILE)
        row = {"rule set": label, "p95": round(watch, 3), "p99": round(alert, 3)}
        for d in days:
            sel = (df["day"] == d).to_numpy()
            found = []
            for i in np.flatnonzero(sel & (z.abs().fillna(0).to_numpy() >= watch)):
                r = df.iloc[i]
                found.append(Alert(r["symbol"], datetime.fromisoformat(r["minute"]), "spread_bps", float(r["spread_bps"]), float(z.iloc[i]),
                                   "ALERT" if abs(z.iloc[i]) >= alert else "WATCH", ""))
            kept = finalize_alerts(found, rules, cum[d])
            row[f"{d[5:]} ALERT spread"] = sum(1 for a in kept if a.severity == "ALERT")
            row[f"{d[5:]} mã có cảnh báo spread"] = len({a.symbol for a in kept})
            row[f"{d[5:]} max |z| spread"] = round(float(z[sel].abs().max()), 1)
            if d == days[-1]:
                for symbol, hhmm in CASES:
                    hit = np.flatnonzero(sel & (df["symbol"] == symbol).to_numpy() & (df["minute"].str[11:16] == hhmm).to_numpy())
                    zz = float(z.iloc[hit[0]]) if len(hit) and pd.notna(z.iloc[hit[0]]) else None
                    sev = next((a.severity for a in kept if a.symbol == symbol and a.minute.strftime("%H:%M") == hhmm), "không có cảnh báo")
                    row[f"{symbol} {hhmm} z"] = round(zz, 1) if zz is not None else None
                    row[f"{symbol} {hhmm} mức"] = sev
        rows.append(row)
    out = pd.DataFrame(rows)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.out, index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250)
    print(out.T.to_string(header=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
