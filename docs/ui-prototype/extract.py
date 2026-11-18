"""Extract a small JSON for the design prototype from a COPY of the 2026-11-18 collected database (read-only)."""
import json
import sqlite3
import sys
from collections import defaultdict
from datetime import date, datetime
from statistics import median

sys.path.insert(0, r"D:\GPM1_CK\src")
from liquidity_lens.app import queries as q  # noqa: E402
from liquidity_lens.config import TZ  # noqa: E402

DB = sys.argv[1]
OUT = sys.argv[2]
DAY = date(2026, 11, 18)
SYMS = "SSI,HPG,VIX,STB,FPT,MWG,DIG,VND,TCB,GEX,NVL,PVS,BSR,OIL,VEA,ACV".split(",")
NM = 360  # minutes 09:00..14:59

conn = q.connect_ro(DB)
ranking = q.liquidity_ranking(conn, DAY)
rank_of = dict(zip(ranking["symbol"], ranking["rank"]))
board_of = dict(zip(ranking["symbol"], ranking["board"]))
episodes = q.alert_episodes(conn, DAY)
alerts = q.alerts_list(conn, DAY)
raw = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
raw.row_factory = sqlite3.Row


def midx(ts: str) -> int:
    d = datetime.fromisoformat(ts).astimezone(TZ)
    return d.hour * 60 + d.minute - 9 * 60


def is_auction(board: str, ts: str) -> bool:
    d = datetime.fromisoformat(ts).astimezone(TZ)
    t = d.hour * 3600 + d.minute * 60 + d.second
    if board == "HOSE" and 9 * 3600 + 15 * 60 <= t < 9 * 3600 + 15 * 60 + 1:
        return True
    if board in ("HOSE", "HNX") and 14 * 3600 + 45 * 60 <= t < 14 * 3600 + 45 * 60 + 1:
        return True
    return False


# ---- global aggregates from every trade tick (one pass)
board_value = defaultdict(float)
value_block = [0.0] * 12            # 30-minute blocks 09:00..15:00, VND bn, continuous trading only
side_qty = defaultdict(int)
total_value = 0.0
for r in raw.execute("SELECT symbol, ts, price, qty, side FROM trade_tick"):
    b = board_of.get(r["symbol"])
    v = r["price"] * r["qty"] / 1e9
    total_value += v
    if b:
        board_value[b] += v
    if r["side"] in ("B", "S"):
        side_qty[r["side"]] += r["qty"]
    if b and not is_auction(b, r["ts"]):
        i = midx(r["ts"]) // 30
        if 0 <= i < 12:
            value_block[i] += v

# spread median per 30-min block per board
blocks = {"HOSE": defaultdict(list), "HNX": defaultdict(list), "UPCOM": defaultdict(list)}
for r in raw.execute("SELECT m.symbol AS s, m.minute AS mi, m.spread_bps AS sp FROM metrics_1m m WHERE m.spread_bps IS NOT NULL"):
    b = board_of.get(r["s"])
    if b:
        blocks[b][midx(r["mi"]) // 30].append(r["sp"])
spread_block = {b: [round(median(blocks[b][i]), 1) if blocks[b][i] else None for i in range(12)] for b in blocks}

ep_block = [0] * 12
for st in episodes["start"]:
    ep_block[min(11, max(0, (st.hour * 60 + st.minute - 540) // 30))] += 1

# ---- per symbol
symbols = []
for s in SYMS:
    b = board_of[s]
    price = [None] * NM
    vol = [0] * NM
    val = [0.0] * NM
    last_price = None
    first_price = None
    qty_all = val_all = 0
    qty_auction = 0
    buckets = [0.0, 0.0, 0.0]      # value share: >=1bn, 100m..1bn, <100m per tick
    side = {"B": 0, "S": 0}
    for r in raw.execute("SELECT ts, price, qty, side FROM trade_tick WHERE symbol=? ORDER BY ts", (s,)):
        v = r["price"] * r["qty"]
        qty_all += r["qty"]
        val_all += v
        if r["side"] in side:
            side[r["side"]] += r["qty"]
        buckets[0 if v >= 1e9 else 1 if v >= 1e8 else 2] += v
        i = midx(r["ts"])
        if is_auction(b, r["ts"]):
            qty_auction += r["qty"]
            continue
        if 0 <= i < NM:
            vol[i] += r["qty"]
            val[i] += v / 1e9
            price[i] = r["price"]
        first_price = first_price or r["price"]
        last_price = r["price"]
    # forward fill price for the chart
    cur = None
    for i in range(NM):
        if price[i] is None:
            price[i] = cur
        else:
            cur = price[i]
    spread = [None] * NM
    obi = [None] * NM
    zvol = [None] * NM
    for r in raw.execute("SELECT minute, spread_bps, obi3, z_volume FROM metrics_1m WHERE symbol=?", (s,)):
        i = midx(r["minute"])
        if 0 <= i < NM:
            spread[i] = None if r["spread_bps"] is None else round(r["spread_bps"], 1)
            obi[i] = None if r["obi3"] is None else round(r["obi3"], 3)
            zvol[i] = None if r["z_volume"] is None else round(r["z_volume"], 2)
    rk = ranking[ranking.symbol == s].iloc[0]
    at = datetime(2026, 11, 18, 14, 59, 59, tzinfo=TZ) if b == "UPCOM" else datetime(2026, 11, 18, 14, 29, 59, tzinfo=TZ)
    bk = q.book_at(conn, s, at)
    book = [] if bk.empty else [[int(r.bid_price), int(r.bid_qty), int(r.ask_price), int(r.ask_qty)] for r in bk.itertuples()]
    ea = episodes[episodes.symbol == s]
    aa = alerts[alerts.symbol == s]
    symbols.append({
        "symbol": s, "board": b, "rank": int(rank_of[s]),
        "lastPrice": last_price, "firstPrice": first_price,
        "qtyAll": qty_all, "valueBn": round(val_all / 1e9, 2), "qtyAuction": qty_auction,
        "sideB": side["B"], "sideS": side["S"],
        "sizeShare": [round(x / sum(buckets) * 100, 1) if sum(buckets) else 0 for x in buckets],
        "spreadMed": round(float(rk.spread_bps_median), 1),
        "depthBid": int(rk.depth_bid3_median), "depthAsk": int(rk.depth_ask3_median),
        "nBars": int(rk.n_bars), "volCont": int(rk.volume_total),
        "obiMean": round(sum(x for x in obi if x is not None) / max(1, sum(1 for x in obi if x is not None)), 3),
        "nAlerts": int(len(aa)), "nEpisodes": int(len(ea)),
        "nVolEp": int((ea.metric == "volume").sum()), "nAlertSev": int((aa.severity == "ALERT").sum()),
        "price": price, "vol": vol, "val": [round(x, 3) for x in val],
        "book": book, "spread": spread, "obi": obi, "zvol": zvol,
    })

top = episodes[episodes.symbol.isin(SYMS)].copy()
top["az"] = top["peak_z"].abs()
top = top.sort_values("az", ascending=False).groupby("metric").head(3).sort_values("az", ascending=False)
top_eps = [{
    "symbol": r.symbol, "metric": r.metric, "start": r.start.strftime("%H:%M"), "end": r.end.strftime("%H:%M"),
    "n": int(r.n_alerts), "peakZ": round(float(r.peak_z), 2), "sev": r.peak_severity,
} for r in top.itertuples()]

thr = q.alert_thresholds(conn)
out = {
    "day": "2026-11-18",
    "nSymbols": int(len(ranking)),
    "boardSymbols": {b: int((ranking.board == b).sum()) for b in ("HOSE", "HNX", "UPCOM")},
    "totalValueBn": round(total_value, 1),
    "boardValueBn": {k: round(v, 1) for k, v in board_value.items()},
    "valueBlock": [round(x, 1) for x in value_block],
    "sideB": side_qty["B"], "sideS": side_qty["S"],
    "spreadBlock": spread_block,
    "medianSpread": {b: round(float(ranking[ranking.board == b].spread_bps_median.median()), 1) for b in ("HOSE", "HNX", "UPCOM")},
    "nAlerts": int(len(alerts)), "nEpisodes": int(len(episodes)), "nAlertSymbols": int(alerts.symbol.nunique()),
    "nAlertSev": int((alerts.severity == "ALERT").sum()), "epBlock": ep_block,
    "thresholds": thr[["metric", "watch", "alert"]].round(3).to_dict("records"),
    "provisional": bool(thr.provisional.all()),
    "topEpisodes": top_eps,
    "symbols": symbols,
}
json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print("ok", len(json.dumps(out)) // 1024, "KB;", len(symbols), "symbols;", out["totalValueBn"], "bn VND")
