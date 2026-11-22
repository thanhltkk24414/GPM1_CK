"""Slippage of buying or selling a fixed amount of money through the 3-level book (analytics/slippage.py).

All books below are INVENTED (sample data), prices in whole VND, quantities in shares.
"""
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import slippage as sl
from liquidity_lens.finance.orderbook import Level

BIDS = (Level(20850, 1000), Level(20800, 2000), Level(20750, 3000))
ASKS = (Level(20950, 1000), Level(21000, 2000), Level(21050, 3000))
MID = 20900.0
ASK_VALUE = 20950 * 1000 + 21000 * 2000 + 21050 * 3000          # 126,100,000: all three ask levels
BID_VALUE = 20850 * 1000 + 20800 * 2000 + 20750 * 3000          # 124,700,000


def bps(vwap):
    return (vwap - MID) / MID * 10000


def test_constants_are_100_million_and_1_billion():
    assert config.SLIPPAGE_NOTIONALS_VND == (100_000_000, 1_000_000_000)
    assert sl.INSUFFICIENT_DEPTH == "không đủ độ sâu 3 mức"


def test_deep_book_inside_the_first_level_costs_half_the_spread():
    r = sl.slippage("buy", 10_000_000, BIDS, ASKS)
    assert r.ok and r.reason is None and r.levels_used == 1
    assert r.filled_qty == 10_000_000 // 20950 and r.vwap == 20950
    assert r.slippage_bps == pytest.approx(bps(20950))                      # (ask - mid) / mid, half the spread


def test_walking_two_levels():
    q = 20950 * 1000 + 21000 * 500                                          # all of level 1 and 500 shares of level 2
    r = sl.slippage("buy", q, BIDS, ASKS)
    assert r.ok and r.levels_used == 2 and r.filled_qty == 1500
    assert r.vwap == pytest.approx(q / 1500) and r.slippage_bps == pytest.approx(bps(q / 1500))


def test_exactly_enough_depth_is_a_result_and_one_dong_more_is_not():
    r = sl.slippage("buy", ASK_VALUE, BIDS, ASKS)
    assert r.ok and r.levels_used == 3 and r.filled_qty == 6000 and r.vwap == pytest.approx(ASK_VALUE / 6000)
    short = sl.slippage("buy", ASK_VALUE + 1, BIDS, ASKS)
    assert not short.ok and short.slippage_bps is None and short.vwap is None and short.reason == "không đủ độ sâu 3 mức"


def test_not_enough_depth_gives_no_number_and_the_reason():
    for side in ("buy", "sell"):
        r = sl.slippage(side, 1_000_000_000, BIDS, ASKS)
        assert (r.ok, r.vwap, r.slippage_bps, r.filled_qty) == (False, None, None, 0) and r.reason == sl.INSUFFICIENT_DEPTH


def test_a_single_level_book():
    one_ask = (Level(20950, 10000),)                                        # worth 209.5 million
    assert sl.slippage("buy", 100_000_000, BIDS, one_ask).ok
    assert sl.slippage("buy", 300_000_000, BIDS, one_ask).reason == sl.INSUFFICIENT_DEPTH
    assert sl.slippage("sell", 100_000_000, (Level(20850, 100),), ASKS).reason == sl.INSUFFICIENT_DEPTH


def test_empty_side_gives_no_mid_and_no_number():
    assert sl.slippage("buy", 1_000_000, (), ASKS).reason == "thiếu phía mua (không có mid)"
    assert sl.slippage("sell", 1_000_000, BIDS, ()).reason == "thiếu phía bán (không có mid)"
    assert sl.slippage("buy", 1_000_000, (), ()).slippage_bps is None


def test_flagged_snapshots_are_skipped():
    for flag in ("EMPTY_BID", "EMPTY_ASK", "CROSSED", "EMPTY_BID,EMPTY_ASK"):
        r = sl.slippage("buy", 1_000_000, BIDS, ASKS, flags=flag)
        assert not r.ok and r.slippage_bps is None and flag.split(",")[0] in r.reason, flag
    assert sl.slippage("buy", 1_000_000, BIDS, ASKS, flags="OTHER").ok          # a flag that is not one of the three does not skip


def test_a_crossed_book_without_a_flag_is_still_refused():
    crossed_asks = (Level(20800, 1000),)                                      # best ask below best bid
    r = sl.slippage("buy", 1_000_000, BIDS, crossed_asks)
    assert not r.ok and "bắt chéo" in r.reason


def test_tiny_amount_is_one_share_or_nothing():
    one_share = sl.slippage("buy", 20950, BIDS, ASKS)                         # money for exactly one share
    assert one_share.ok and one_share.filled_qty == 1 and one_share.slippage_bps == pytest.approx(50 / 20900 * 10000)
    cheap = sl.slippage("buy", 50, BIDS, ASKS)                                # 50 dong = the half spread: not even one share
    assert not cheap.ok and cheap.reason == "Q nhỏ hơn giá của một cổ phiếu"


def test_buy_and_sell_are_symmetric_on_a_mirrored_book():
    bids = (Level(20850, 1000), Level(20800, 2000), Level(20750, 3000))
    asks = (Level(20950, 1000), Level(21000, 2000), Level(21050, 3000))      # mirror of the bids around 20900
    q = 20950 * 1000 + 21000 * 500
    buy = sl.slippage("buy", q, bids, asks)
    mirror_q = 20850 * 1000 + 20800 * 500
    sell = sl.slippage("sell", mirror_q, bids, asks)
    assert buy.ok and sell.ok and buy.slippage_bps == pytest.approx(sell.slippage_bps) and buy.filled_qty == sell.filled_qty
    assert sell.slippage_bps > 0                                              # a cost on both sides: (mid - vwap) / mid for a sell
    assert sell.vwap < MID < buy.vwap


def test_sell_walks_the_bids_best_price_first_even_if_given_unsorted():
    r = sl.slippage("sell", 20850 * 1000 + 20800 * 100, tuple(reversed(BIDS)), tuple(reversed(ASKS)))
    assert r.ok and r.levels_used == 2 and r.filled_qty == 1100


def test_prices_stay_whole_dong_and_unknown_side_is_refused():
    r = sl.slippage("buy", 5_000_000, BIDS, ASKS)
    assert isinstance(r.filled_qty, int)
    with pytest.raises(ValueError):
        sl.slippage("hold", 1, BIDS, ASKS)
    with pytest.raises(ValueError):
        sl.slippage("buy", 0, BIDS, ASKS)


def test_zero_quantity_levels_are_ignored():
    asks = (Level(20950, 0), Level(21000, 5000))
    r = sl.slippage("buy", 21000 * 100, BIDS, asks)
    assert r.ok and r.levels_used == 1 and r.vwap == 21000
