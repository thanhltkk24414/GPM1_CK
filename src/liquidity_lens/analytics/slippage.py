"""Slippage of buying or selling a fixed amount of money through the 3-level order book.

An ESTIMATE from the book of one snapshot: it is not an executed price and not a forecast. Prices are whole VND, quantities are shares
(the unit was checked against the collected data, docs/design.md section 14).

For an amount Q (VND), a BUY walks the asks from the best (lowest) price upward and takes at each level
    x = min(level quantity, floor(remaining money / level price))      shares
until the money is used or the three levels are gone. A SELL is symmetric on the bids from the best (highest) price downward, with Q the
value to sell. Then
    VWAP         = sum(price * x) / sum(x)
    mid          = (best bid + best ask) / 2
    slippage_bps = (VWAP - mid) / mid * 10000           buy
                   (mid - VWAP) / mid * 10000           sell, so a cost is positive on both sides
If the three levels together are worth less than Q, the result is EMPTY with the reason "không đủ độ sâu 3 mức": nothing is filled in.
A snapshot flagged EMPTY_BID, EMPTY_ASK or CROSSED, a side with no level (no mid) and a book whose best bid is above its best ask give no number.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from liquidity_lens.finance.orderbook import Level

INSUFFICIENT_DEPTH = "không đủ độ sâu 3 mức"
SKIP_FLAGS = ("EMPTY_BID", "EMPTY_ASK", "CROSSED")
BUY, SELL = "buy", "sell"


@dataclass(frozen=True)
class SlippageResult:
    side: str
    q: int
    vwap: float | None
    slippage_bps: float | None
    filled_qty: int
    levels_used: int
    reason: str | None          # None when there is a number

    @property
    def ok(self) -> bool:
        return self.reason is None


def _empty(side: str, q: int, reason: str) -> SlippageResult:
    return SlippageResult(side, q, None, None, 0, 0, reason)


def slippage(side: str, q: int, bids: Sequence[Level], asks: Sequence[Level], flags: str = "") -> SlippageResult:
    """Slippage (bps) of `side` ("buy" or "sell") for an amount of `q` VND against the given levels; see the module docstring."""
    if side not in (BUY, SELL):
        raise ValueError("side must be 'buy' or 'sell'")
    if q <= 0:
        raise ValueError("q must be positive")
    present = [f for f in SKIP_FLAGS if f in {x.strip() for x in (flags or "").split(",")}]
    if present:
        return _empty(side, q, f"snapshot có cờ {','.join(present)}")
    bid_levels = sorted((lv for lv in bids if lv.qty > 0), key=lambda lv: -lv.price)
    ask_levels = sorted((lv for lv in asks if lv.qty > 0), key=lambda lv: lv.price)
    if not bid_levels:
        return _empty(side, q, "thiếu phía mua (không có mid)")
    if not ask_levels:
        return _empty(side, q, "thiếu phía bán (không có mid)")
    best_bid, best_ask = bid_levels[0].price, ask_levels[0].price
    if best_bid > best_ask:
        return _empty(side, q, "sổ bắt chéo (giá mua tốt nhất cao hơn giá bán tốt nhất)")
    mid = (best_bid + best_ask) / 2
    book = ask_levels if side == BUY else bid_levels
    if sum(lv.price * lv.qty for lv in book[:3]) < q:
        return _empty(side, q, INSUFFICIENT_DEPTH)
    remaining, value, shares, used = q, 0, 0, 0
    for lv in book[:3]:
        x = min(lv.qty, remaining // lv.price)
        if x <= 0:
            break
        value += lv.price * x
        shares += x
        remaining -= lv.price * x
        used += 1
        if remaining <= 0:
            break
    if shares == 0:
        return _empty(side, q, "Q nhỏ hơn giá của một cổ phiếu")
    vwap = value / shares
    bps = (vwap - mid) / mid * 10000 if side == BUY else (mid - vwap) / mid * 10000
    return SlippageResult(side, q, vwap, bps, shares, used, None)
