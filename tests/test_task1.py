"""Task 1 (interface only, no change of any calculation): common header, methods page, one unit for traded volume, episode length,
slippage column title with the snapshot time, a search box on the symbol page. SAMPLE DATA only (tests/fixtures/sample_db.py)."""
import re
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import html_ui
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")

ROWS = pd.DataFrame({
    "rank": [1, 2], "symbol": ["FPT", "ACV"], "board": ["HOSE", "UPCOM"], "last_price": [47000, None], "volume_total": [15_300_000, 482_100],
    "trade_value": [721_800_000_000, None], "spread_bps_median": [10.6, 26.4], "depth_bid3_median": [1_000_000.0, 500.0], "depth_ask3_median": [900.0, 400.0],
    "slippage_buy_bps": [7.5, float("nan")], "slippage_snapshot": [pd.Timestamp("2026-11-18 14:29:58"), pd.Timestamp("2026-11-18 14:27:03")],
    "spread_trend": [[8.0, 9.0, 10.0], [20.0, 30.0]], "n_bars": [120, 90]})


# ---- 2. header
def test_header_has_name_goal_and_audience():
    h = html_ui.app_header_html(v.PRODUCT_GOAL, v.PRODUCT_AUDIENCE)
    assert "Liquidity Lens" in h and "giám sát thanh khoản" in v.PRODUCT_GOAL.lower() and "mất cân bằng sổ lệnh" in v.PRODUCT_GOAL
    for who in ("nhà đầu tư cá nhân", "chuyên viên phân tích", "sinh viên", "nhà nghiên cứu"):
        assert who in v.PRODUCT_AUDIENCE.lower(), who
    assert "ll-appheader" in h and v.PRODUCT_GOAL in h.replace("&amp;", "&") or "Giám sát thanh khoản" in h
    assert not any(w in (v.PRODUCT_GOAL + v.PRODUCT_AUDIENCE).lower() for w in ("nên mua", "nên bán", "khuyến nghị mua"))


# ---- 4. one unit for traded volume
def test_volume_column_is_in_thousand_shares_and_says_so():
    h = html_ui.rank_table_html(ROWS)
    assert "KL khớp (nghìn cp)" in h and "15.300,0" in h and "482,1" in h
    assert " tr<" not in h and "15,3 tr" not in h and ">482,1 N<" not in h                 # no mixed "tr" and "N" any more
    assert "Độ sâu 3 mức (tỷ đồng)" in h and "nghìn cp" not in h.split("KL khớp (nghìn cp)")[1].split("</tr>")[0].replace("GTGD", "")


# ---- 6. slippage column
def test_slippage_title_carries_the_snapshot_time_and_cells_their_own():
    label = v.slippage_title(ROWS["slippage_snapshot"])
    assert label == "Slippage mua 100tr (snapshot 14:29)"
    h = html_ui.rank_table_html(ROWS, slippage_title=label)
    assert label in h and 'title="snapshot 14:29:58"' in h and 'title="snapshot 14:27:03"' in h
    assert v.slippage_title(pd.Series([], dtype="datetime64[ns]")) == "Slippage mua 100tr"
    assert "—" in v.SLIPPAGE_DASH_NOTE and "ba mức" in v.SLIPPAGE_DASH_NOTE and "độ sâu" in v.SLIPPAGE_DASH_NOTE


# ---- 5. episode length
def test_episode_length_counts_both_end_minutes():
    conn = q.connect_ro(S.build_sample_db(Path(__import__("tempfile").mkdtemp()) / "s.db"))
    ep = q.alert_episodes(conn, day=S.DAY)
    conn.close()
    assert not ep.empty
    expect = ((ep["end"] - ep["start"]).dt.total_seconds() // 60 + 1).astype(int)
    assert list(ep["duration_minutes"]) == list(expect) and ep["duration_minutes"].min() >= 1


# ---- pages
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return str(S.build_sample_db(tmp_path_factory.mktemp("t1") / "s.db"))


def _app(db_path: str, page: str | None = None) -> AppTest:
    config.DB_PATH = Path(db_path)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    if page:
        at.session_state["page"] = page
    at.run()
    assert not at.exception
    return at


def _text(at: AppTest) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.caption]
    parts += [getattr(e, "value", None) or e.proto.body for e in at.get("html")] + [e.label for e in at.expander]
    return "\n".join(parts)


@pytest.mark.parametrize("page", ["Xếp hạng thanh khoản", "Chi tiết mã", "Cảnh báo", "Phương pháp & giới hạn"])
def test_every_page_has_the_header(db, page):
    text = _text(_app(db, page))
    assert "ll-appheader" in text and "Giám sát thanh khoản" in text


@pytest.mark.parametrize("page", ["Xếp hạng thanh khoản", "Chi tiết mã", "Cảnh báo"])
def test_methods_expander_is_gone_from_the_other_pages_and_replaced_by_a_link(db, page):
    at = _app(db, page)
    assert not [e for e in at.expander if e.label == "Phương pháp tính và giới hạn"]
    assert any("Phương pháp & giới hạn" in (b.label or "") for b in at.button)


def test_methods_page_holds_the_text_once(db):
    at = _app(db, "Phương pháp & giới hạn")
    text = _text(at)
    assert "spread_bps" in text and "Giới hạn đã biết" in text and "Mục tiêu" in text and "Đối tượng" in text
    assert text.count("Giới hạn đã biết") == 1


def test_link_button_opens_the_methods_page(db):
    at = _app(db, "Cảnh báo")
    [b for b in at.button if "Phương pháp & giới hạn" in (b.label or "")][0].click().run()
    assert not at.exception and at.session_state["page"] == "Phương pháp & giới hạn"


# ---- 7. search box on the symbol page
def test_symbol_page_has_a_searchable_symbol_box_at_the_top(db):
    at = _app(db, "Chi tiết mã")
    boxes = {s.label: s for s in at.selectbox}
    assert "Chọn mã (gõ để tìm)" in boxes
    box = boxes["Chọn mã (gõ để tìm)"]
    assert set(box.options) >= {"AAA", "HHH", "UUU"}
    box.select("HHH").run()
    assert not at.exception and {x.label: x for x in at.selectbox}["Chọn mã (gõ để tìm)"].value == "HHH"


# ---- 6 on the page
def test_ranking_page_shows_the_slippage_title_and_the_dash_note(db):
    at = _app(db)
    text = _text(at)
    assert re.search(r"Slippage mua 100tr \(snapshot \d\d:\d\d\)", text) and "KL khớp (nghìn cp)" in text
    assert v.SLIPPAGE_DASH_NOTE in text
