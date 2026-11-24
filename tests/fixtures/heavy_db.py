"""SAMPLE DATA, NOT MARKET DATA.

Two INVENTED symbols (AAA on HOSE, BBB on HNX) with invented quantities and periodic spikes, so that the alerts under the fixed thresholds
2.0 / 3.0 differ from the alerts under percentile thresholds (heavy tails, as in real data). Written through the real collector Pipeline.
`build_heavy_db` returns a database in the state a COMPLETED materialize leaves: metrics_1m and alerts calibrated on the day.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from liquidity_lens.analytics.calibration import calibrate_thresholds, rebuild_alerts
from liquidity_lens.analytics.alerts import AlertRules
from liquidity_lens.analytics.materialize import materialize_metrics
from liquidity_lens.collector.pipeline import Pipeline
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

DAY = date(2026, 11, 18)


def build_heavy_db(path: Path) -> Path:
    conn = init_db(path)
    save_symbol_board(conn, {"AAA": "HOSE", "BBB": "HNX"})
    p = Pipeline(conn, today=DAY)
    p.handle("market_flag", {"b": "HOSE", "t": "2026/11/18 09:15:00", "f": "LO"}, datetime(2026, 11, 18, 9, 15, 0, 300000, tzinfo=TZ))
    p.handle("market_flag", {"b": "HNX", "t": "2026/11/18 09:00:00", "f": "LO"}, datetime(2026, 11, 18, 9, 0, 0, 300000, tzinfo=TZ))
    t = datetime(2026, 11, 18, 9, 20, tzinfo=TZ)
    for i in range(110):
        for sym, k in (("AAA", 1), ("BBB", 2)):
            spike = (i % 9 == 0 and i) if sym == "AAA" else (i % 13 == 0 and i)
            bid = 100 + (i * 7 * k) % 23 + (900 if spike else 0) + (250 if (i + k) % 11 == 0 else 0)
            payload = {"s": sym, "t": t.strftime("%Y/%m/%d %H:%M:10"),
                       "bids": [["20850", str(bid)], ["20800", "200"], ["20750", "300"]] + [["0", "0"]] * 7,
                       "asks": [["20950", "100"], ["21000", "200"], ["21050", "300"]] + [["0", "0"]] * 7}
            p.handle("quote", payload, t.replace(second=10, microsecond=120000))
            qty = 100 + (i * 13) % 40 + (4000 if spike else 0)
            p.handle("trade", {"s": sym, "t": t.strftime("%Y/%m/%d %H:%M:20") + ".250", "p": "20900", "q": str(qty), "a": "20900",
                               "si": "B", "o": "20900", "h": "20900", "l": "20900", "v": str(qty)}, t.replace(second=20, microsecond=300000))
        t += timedelta(minutes=1)
    p.flush()
    materialize_metrics(conn, DAY, window=10, min_periods=5, watch=2.0, alert=3.0, zscore_method="standard", volume_sigma_floor_rel=0.0,
                        volume_sigma_floor_abs=0.0, alert_rules=AlertRules())    # the rules before Task 3: the sample data trades far less than 0.5 billion VND       # the old first phase ...
    rebuild_alerts(conn, DAY, calibrate_thresholds(conn, [DAY.isoformat()]))                # ... then the calibrated alerts: a completed day
    conn.close()
    return path
