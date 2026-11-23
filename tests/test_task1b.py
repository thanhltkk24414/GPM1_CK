"""Task 1, review of the first version: no placeholder in any displayed text, methods sentences computed from the database, two different
signs in the slippage column ("—" thin book, "n/a" unusable snapshot), reconcile table exported for the report. SAMPLE DATA only."""
import ast
import csv
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import slippage as sl
from liquidity_lens.analytics import validation as val
from liquidity_lens.app import html_ui
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
PLACEHOLDERS = ("[Kiểm tra]", "TODO", "TBD")


# ------------------------------------------------------------------------------------------ no placeholder in the displayed text
def test_methods_text_has_no_placeholder():
    for text in (v.METHODS_MARKDOWN, *v.METRIC_NOTES.values(), v.DISCLAIMER, v.PRODUCT_GOAL, v.PRODUCT_AUDIENCE):
        assert not any(p in text for p in PLACEHOLDERS)


def test_no_string_of_the_app_holds_a_placeholder():
    bad = []
    for path in sorted(APP.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and any(p in node.value for p in PLACEHOLDERS):
                bad.append((path.name, node.value[:60]))
    assert not bad, bad
    assert not any(p in (APP / "static" / "style.css").read_text(encoding="utf-8") for p in PLACEHOLDERS)


# ------------------------------------------------------------------------------------------ sentences from numbers
def _rates():
    rows = []
    for day, mid, late, n_late in (("2026-11-18", (10.8, 9.8, 11.0), 14.3, 900), ("2026-11-19", (11.6, 10.9, 10.4), 12.8, 900),
                                   ("2026-11-23", (10.5, 10.2, 13.1), 12.3, 900), ("2026-11-20", (10.0, 10.0, 10.0), 99.0, 40)):
        for b, r in zip(("10:00", "10:30", "11:00"), mid):
            rows.append({"day": day, "bin": b, "n_bars": 1000, "n_alert_bars": round(r * 10), "rate": r})
        rows.append({"day": day, "bin": "14:00", "n_bars": n_late, "n_alert_bars": 1, "rate": late})
    return pd.DataFrame(rows)


def test_late_session_sentence_is_built_from_the_rates_and_skips_a_partial_day():
    s = v.late_alert_sentence(_rates())
    assert s == ("Tỷ lệ phút có cảnh báo ở 14:00–14:29 cao hơn giữa buổi (10:00–11:29) ở 18/11 (14,3% so với 9,8–11,0%) và 19/11 (12,8% so với 10,4–11,6%). "
                 "Ở 23/11 thì không cao hơn (12,3% so với 10,2–13,1%). Chênh lệch nhỏ, mới có 3 phiên, nguyên nhân chưa kiểm chứng.")
    assert "20/11" not in s                                                                      # 14:00 bin had under half of the usual bars
    full = _rates()
    full.loc[full["day"] == "2026-11-20", "n_bars"] = 1000                                      # enough bars, but a day of config.KNOWN_DATA_LOSS
    assert "20/11" not in v.late_alert_sentence(full) and "mới có 3 phiên" in v.late_alert_sentence(full)
    assert "chưa đủ dữ liệu" in v.late_alert_sentence(pd.DataFrame(columns=_rates().columns)).lower()


def test_volume_sentence():
    table = pd.DataFrame({"day": ["2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23"], "n_match": [15, 15, 0, 15], "n_total": [15] * 4,
                          "note": ["", "", "mất dữ liệu 13:00–14:18", ""]})
    s = v.volume_sentence(table)
    assert "15/15 mã khớp đúng ở các phiên 18/11, 19/11 và 23/11" in s
    assert "Phiên 20/11 không khớp do mất dữ liệu 13:00–14:18." in s
    assert "Các mã ngoài 15 mã đối chiếu mỗi ngày chưa được kiểm chứng." in s
    assert "chưa có dữ liệu" in v.volume_sentence(table.iloc[0:0]).lower()


def test_methods_markdown_puts_the_sentences_in_the_volume_and_late_session_lines():
    text = v.methods_markdown("SENT_VOLUME.", "SENT_LATE.")
    assert "SENT_VOLUME." in text and "SENT_LATE." in text and "{VOLUME_CHECK}" not in text and "{LATE_ALERTS}" not in text
    assert "mỗi bản tin là một lần khớp, không phải một lệnh đặt" in text and "khớp định kỳ ATO/ATC chưa nằm trong chỉ số nào" in text
    assert not any(p in text for p in PLACEHOLDERS)


# ------------------------------------------------------------------------------------------ database functions
@pytest.fixture()
def conn(tmp_path):
    path = S.build_sample_db(tmp_path / "s.db")
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    yield c
    c.close()


def _add_summary(conn, code, total_match, day="2026-11-18"):
    conn.execute("CREATE TABLE IF NOT EXISTS daily_summary (kind TEXT, code TEXT, trading_date TEXT, total_match INTEGER, total_match_value REAL, total_deal INTEGER, "
                 "total_deal_value REAL, open REAL, high REAL, low REAL, close REAL, fetched_at TEXT, raw TEXT)")
    conn.execute("INSERT INTO daily_summary (kind, code, trading_date, total_match) VALUES ('symbol', ?, ?, ?)", (code, day, total_match))
    conn.commit()


def test_volume_reconcile_counts_symbols_whose_tick_total_equals_total_match(conn):
    aaa = conn.execute("SELECT SUM(qty) FROM trade_tick WHERE symbol='AAA'").fetchone()[0]
    hhh = conn.execute("SELECT SUM(qty) FROM trade_tick WHERE symbol='HHH'").fetchone()[0]
    _add_summary(conn, "AAA", aaa)
    _add_summary(conn, "HHH", (hhh or 0) + 1)                                                          # one share off: not a match
    rows = val.volume_reconcile_table(conn)
    assert rows == [{"day": "2026-11-18", "n_match": 1, "n_total": 2, "note": ""}]


def test_volume_reconcile_note_of_a_known_loss_and_missing_table(conn, monkeypatch):
    assert val.volume_reconcile_table(conn) == []                                              # no daily_summary table: empty, no error
    monkeypatch.setitem(config.KNOWN_DATA_LOSS, "2026-11-18", "mất dữ liệu 13:00–14:18")
    _add_summary(conn, "AAA", 1)
    assert val.volume_reconcile_table(conn)[0]["note"] == "mất dữ liệu 13:00–14:18"


def test_csv_of_the_reconcile_table(conn, tmp_path):
    _add_summary(conn, "AAA", conn.execute("SELECT SUM(qty) FROM trade_tick WHERE symbol='AAA'").fetchone()[0])
    out = tmp_path / "volume_reconcile.csv"
    val.write_volume_reconcile_csv(val.volume_reconcile_table(conn), out)
    rows = list(csv.reader(out.open(encoding="utf-8-sig")))
    assert rows[0] == ["Ngày", "Số mã khớp", "Số mã đối chiếu", "Ghi chú"] and rows[1][:3] == ["2026-11-18", "1", "1"]


def test_alert_rate_by_half_hour_is_the_share_of_bars_with_an_alert(conn):
    t = pd.DataFrame(val.alert_rate_by_halfhour(conn))
    assert list(t.columns) == ["day", "bin", "n_bars", "n_alert_bars", "rate"]
    n_bars = conn.execute("SELECT COUNT(*) FROM metrics_1m").fetchone()[0]
    n_alert = conn.execute("SELECT COUNT(*) FROM (SELECT DISTINCT symbol, minute FROM alerts)").fetchone()[0]
    assert t["n_bars"].sum() == n_bars and t["n_alert_bars"].sum() == n_alert
    assert ((t["rate"] - 100 * t["n_alert_bars"] / t["n_bars"]).abs() < 1e-9).all()


# ------------------------------------------------------------------------------------------ the two signs of the slippage column
@pytest.fixture()
def ro(tmp_path):
    path = S.build_sample_db(tmp_path / "s.db")
    c = sqlite3.connect(path)
    c.execute("UPDATE book_snapshot SET flags = 'CROSSED' WHERE symbol = 'HHH'")                 # unusable snapshot
    c.execute("UPDATE book_snapshot SET ask_q1 = 1, ask_q2 = 1, ask_q3 = 1 WHERE symbol = 'UUU'")  # thin book
    c.commit()
    c.close()
    r = q.connect_ro(path)
    yield r
    r.close()


def test_slippage_ranking_tells_thin_book_from_unusable_snapshot(ro):
    t = q.slippage_ranking(ro, S.DAY, q=1_000_000).set_index("symbol")
    assert t.loc["AAA", "reason"] == "" and t.loc["AAA", "slippage_buy_bps"] > 0
    assert t.loc["UUU", "reason"] == sl.INSUFFICIENT_DEPTH and pd.isna(t.loc["UUU", "slippage_buy_bps"])
    assert t.loc["HHH", "reason"].startswith("snapshot có cờ") and pd.isna(t.loc["HHH", "slippage_buy_bps"])


def test_slippage_text_signs():
    assert v.slippage_text(7.46, "") == "7.5"
    assert v.slippage_text(float("nan"), sl.INSUFFICIENT_DEPTH) == "—"
    assert v.slippage_text(float("nan"), "snapshot có cờ CROSSED") == "n/a"
    assert v.slippage_text(float("nan"), "thiếu phía bán (không có mid)") == "n/a"
    assert v.slippage_text(float("nan"), "") == "—"                                              # no snapshot information at all


def test_html_table_shows_the_two_signs_and_the_note_explains_both():
    rows = pd.DataFrame({
        "rank": [1, 2, 3], "symbol": ["AAA", "UUU", "HHH"], "board": ["HOSE", "UPCOM", "HNX"], "last_price": [1, 1, 1], "volume_total": [1, 1, 1],
        "trade_value": [1, 1, 1], "spread_bps_median": [1.0] * 3, "depth_bid3_median": [1.0] * 3, "depth_ask3_median": [1.0] * 3,
        "slippage_buy_bps": [7.5, float("nan"), float("nan")], "slippage_reason": ["", sl.INSUFFICIENT_DEPTH, "snapshot có cờ CROSSED"],
        "spread_trend": [[1.0, 2.0]] * 3, "n_bars": [1] * 3})
    h = html_ui.rank_table_html(rows)
    cells = [c for c in h.split('<td class="r"') if "7,5" in c or "—<" in c or "n/a<" in c]
    assert any(">7,5<" in c for c in cells) and any(c.split("</td>")[0].endswith(">—") for c in cells) and any(c.split("</td>")[0].endswith(">n/a") for c in cells)
    assert 'title="snapshot có cờ CROSSED"' in h or "cờ CROSSED" in h
    note = v.SLIPPAGE_DASH_NOTE
    assert "—" in note and "n/a" in note and "không đủ độ sâu" in note and "cờ" in note
