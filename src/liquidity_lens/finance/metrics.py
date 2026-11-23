"""Pure order book metrics. Only the visible levels are used, never the full book."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from liquidity_lens.finance.orderbook import BookSnapshot, Level


def _levels(b: BookSnapshot, side: Literal["bid", "ask"], k: int) -> tuple[Level, ...]:
    return (b.bids if side == "bid" else b.asks)[:k]


def mid_price(b: BookSnapshot) -> float | None:
    if not b.bids or not b.asks:
        return None
    return (b.bids[0].price + b.asks[0].price) / 2


def spread_abs(b: BookSnapshot) -> int | None:
    if not b.bids or not b.asks:
        return None
    return b.asks[0].price - b.bids[0].price


def spread_bps(b: BookSnapshot) -> float | None:
    mid = mid_price(b)
    spread = spread_abs(b)
    if mid is None or spread is None or mid == 0:
        return None
    return spread / mid * 10000


def tick_size(price: float | None, exchange: str | None, symbol: str | None = None) -> int | None:
    """Price step (VND) of a stock quote at `price` on `exchange`, or None when the board is not HOSE, HNX or UPCOM or the price is not positive.

    Table (verified by the project owner from HDBS "Hướng dẫn GD CKCS" 11/2025 and DNSE "Cập nhật quy định giao dịch sau KRX"; to be re-checked
    against the regulation in force when it changes):
      HOSE, shares and closed-end funds: price < 10,000 -> 10; 10,000 <= price < 50,000 -> 50 (the last quote of the band is 49,950); price >= 50,000 -> 100.
      HOSE, ETF and covered warrants: 10 at every price. A symbol that is not three characters long is treated as one of them
      (Vietnamese stock codes have exactly three characters; docs/design.md, section on limits).
      HNX and UPCOM, continuous matching of shares: 100.
    Evaluated at the mid price, so a quote that straddles a band edge can give a spread that is not a whole number of ticks.
    """
    if price is None or not price > 0 or exchange not in ("HOSE", "HNX", "UPCOM"):
        return None
    if exchange != "HOSE":
        return 100
    if symbol is not None and len(symbol) != 3:
        return 10
    return 10 if price < 10_000 else 50 if price < 50_000 else 100


def ticks_between(bid: float | None, ask: float | None, exchange: str | None, symbol: str | None = None) -> float | None:
    """Number of price steps between `bid` and `ask`, counted on the price grid: when the two prices lie in different step bands (HOSE shares: edges at
    10,000 and 50,000) the steps of each band are added. Example: bid 49,550 and ask 52,900 on HOSE -> 450 / 50 + 2,900 / 100 = 9 + 29 = 38.
    Inside one band this is (ask - bid) / step, as before. A price that is not on the grid gives a fraction (the integrity check looks for those).
    None when a price is missing, ask <= bid, or the exchange is not HOSE, HNX or UPCOM. The step table and its sources: tick_size."""
    if bid is None or ask is None or not ask > bid or tick_size(bid, exchange, symbol) is None:
        return None
    if exchange != "HOSE" or (symbol is not None and len(symbol) != 3):
        return (ask - bid) / tick_size(bid, exchange, symbol)
    total, lo = 0.0, float(bid)
    for edge, step in ((10_000, 10), (50_000, 50)):               # bands: < 10,000 step 10; < 50,000 step 50; above step 100
        if lo < edge:
            top = min(float(ask), edge)
            total += (top - lo) / step
            lo = top
        if lo >= ask:
            return total
    return total + (float(ask) - lo) / 100


def depth_vnd_3(b: BookSnapshot) -> int:
    """Value in VND of the best three levels of both sides: sum(price x quantity) over 3 bid levels plus 3 ask levels."""
    return depth_value(b, "bid", 3) + depth_value(b, "ask", 3)


def spread_ticks(b: BookSnapshot, tick: int) -> float | None:
    spread = spread_abs(b)
    if spread is None or tick <= 0:
        return None
    return spread / tick


def depth_qty(b: BookSnapshot, side: Literal["bid", "ask"], k: int) -> int:
    return sum(lv.qty for lv in _levels(b, side, k))


def depth_value(b: BookSnapshot, side: Literal["bid", "ask"], k: int) -> int:
    return sum(lv.price * lv.qty for lv in _levels(b, side, k))


def obi(b: BookSnapshot, k: int) -> float | None:
    if not b.bids or not b.asks:
        return None
    bid_q = depth_qty(b, "bid", k)
    ask_q = depth_qty(b, "ask", k)
    total = bid_q + ask_q
    if total == 0:
        return None
    return (bid_q - ask_q) / total


@dataclass(frozen=True)
class SlippageResult:
    filled: bool
    avg_price: float | None
    slippage_bps: float | None


def buy_slippage(b: BookSnapshot, qty: int, k: int = 3) -> SlippageResult:
    """Walk the ask side for a buy of `qty`. No extrapolation beyond the visible k levels."""
    mid = mid_price(b)
    if qty <= 0 or mid is None or mid == 0:
        return SlippageResult(False, None, None)
    remaining = qty
    cost = 0
    for lv in _levels(b, "ask", k):
        take = min(remaining, lv.qty)
        cost += take * lv.price
        remaining -= take
        if remaining == 0:
            break
    if remaining > 0:
        return SlippageResult(False, None, None)
    avg = cost / qty
    return SlippageResult(True, avg, (avg - mid) / mid * 10000)
