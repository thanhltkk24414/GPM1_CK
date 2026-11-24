"""Slippage in the query layer and the dashboard. SAMPLE DATA (tests/fixtures/sample_db.py: invented symbols, books worth a few million VND)."""
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

SMALL = (1_000_000, 100_000_000)          # the sample books hold ~6 million VND per side, so 100 million is never deep enough


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("sl") / "s.db"))
    yield c
    c.close()


def _at(h, m, s=30):
    return datetime(S.DAY.year, S.DAY.month, S.DAY.day, h, m, s, tzinfo=config.TZ)


def test_slippage_at_columns_rows_and_numbers(conn):
    s = q.slippage_at(conn, "AAA", _at(9, 30), notionals=SMALL)
    assert list(s.columns) == q.SLIPPAGE_COLUMNS
    assert [(r.side, r.q) for r in s.itertuples()] == [("buy", 1_000_000), ("sell", 1_000_000), ("buy", 100_000_000), ("sell", 100_000_000)]
    small, big = s[s.q == 1_000_000], s[s.q == 100_000_000]
    assert small["slippage_bps"].notna().all() and (small["reason"].fillna("") == "").all()
    assert big["slippage_bps"].isna().all() and (big["reason"] == "không đủ độ sâu 3 mức").all()
    book = q.book_at(conn, "AAA", _at(9, 30))
    ask1, bid1 = int(book["ask_price"].iloc[0]), int(book["bid_price"].iloc[0])
    mid = (ask1 + bid1) / 2
    buy = small[small.side == "buy"].iloc[0]
    assert buy["vwap"] == pytest.approx(ask1) and buy["slippage_bps"] == pytest.approx((ask1 - mid) / mid * 10000)   # one level: half the spread


def test_slippage_at_uses_the_snapshot_at_or_before_the_time_and_names_it(conn):
    s = q.slippage_at(conn, "AAA", _at(9, 30), notionals=SMALL)
    assert s["snapshot_ts"].iloc[0] <= pd.Timestamp(_at(9, 30)) and s["snapshot_ts"].nunique() == 1


def test_no_snapshot_or_unknown_symbol_gives_a_typed_empty_frame(conn):
    for e in (q.slippage_at(conn, "AAA", _at(9, 0, 0)), q.slippage_at(conn, "ZZZ", _at(9, 30))):
        assert e.empty and list(e.columns) == q.SLIPPAGE_COLUMNS


def test_default_notionals_are_the_two_config_amounts(conn):
    s = q.slippage_at(conn, "AAA", _at(9, 30))
    assert sorted(s["q"].unique()) == sorted(config.SLIPPAGE_NOTIONALS_VND)


def test_slippage_ranking_columns_and_symbols(conn):
    r = q.slippage_ranking(conn, S.DAY, q=1_000_000)
    assert list(r.columns) == q.SLIPPAGE_RANKING_COLUMNS
    assert {"AAA", "HHH", "UUU"} <= set(r["symbol"])
    assert r.loc[r.symbol == "AAA", "slippage_buy_bps"].notna().all()
    assert set(q.slippage_ranking(conn, S.DAY, board="HNX", q=1_000_000)["symbol"]) == {"HHH"}
    assert q.slippage_ranking(conn, pd.Timestamp("2026-11-30").date()).empty


def test_slippage_ranking_with_the_default_amount_has_no_number_on_a_thin_book(conn):
    r = q.slippage_ranking(conn, S.DAY)
    assert r["slippage_buy_bps"].isna().all()                       # 100 million does not fit the sample books


def test_label_text_says_it_is_an_estimate():
    assert v.SLIPPAGE_LABEL == ("Ước lượng từ sổ 3 mức tại thời điểm snapshot, không phải giá khớp thực tế, không phải dự báo.")


# ------------------------------------------------------------------------------------------ dashboard
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py")


def _page(path, page=None):
    config.DB_PATH = Path(path)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    if page:
        at.sidebar.radio[0].set_value(page).run()
    return at


def _text(at):
    parts = [e.value for e in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.caption]
    parts += [e.value for e in at.subheader] + [e.value for e in at.success]
    return "\n".join(parts)


def test_symbol_detail_shows_both_amounts_buy_and_sell_and_the_label(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    path = S.build_sample_db(tmp_path / "ui.db")
    at = _page(path, "Chi tiết mã")
    assert not at.exception
    text = _text(at)
    assert v.SLIPPAGE_LABEL in text and "Slippage" in text
    grids = [d.value for d in at.dataframe if "Lượng tiền" in d.value.columns]
    assert len(grids) == 1 and len(grids[0]) == 4
    assert list(grids[0]["Lượng tiền"]) == ["100 triệu", "100 triệu", "1 tỷ", "1 tỷ"] and list(grids[0]["Phía"]) == ["Mua", "Bán", "Mua", "Bán"]
    assert set(grids[0]["Ghi chú"]) == {"không đủ độ sâu 3 mức"}                          # the sample book is too thin for both amounts
    g = grids[0]
    empty = g[g["Ghi chú"] == "không đủ độ sâu 3 mức"]
    assert len(empty) == 4 and set(empty["Slippage (bps)"]) == {"—"} and set(empty["Giá khớp ước tính (VWAP, đồng)"]) == {"—"}
    assert not any("None" in str(x) or "nan" in str(x).lower() for x in g.to_numpy().ravel())


def test_ranking_page_has_the_slippage_column_when_it_is_fast_enough(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    path = S.build_sample_db(tmp_path / "ui2.db")
    at = _page(path)
    assert not at.exception
    assert {"slip_buy_1b_median", "slip_buy_100m_median", "depth_ok_1b_pct"} <= set(at.dataframe[0].value.columns)     # median over the minute bars
    assert v.SLIPPAGE_LABEL in _text(at)
