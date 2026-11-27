"""A volume mismatch against securitiesSummary that equals the measured total_vol gap of the symbol is named as such, on the methods page and
in the caption of the validation page; it is read from the measured gap table, never typed. SAMPLE data (invented symbols), not market data."""
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import total_vol_gaps as tvg
from liquidity_lens.analytics import validation as val
from liquidity_lens.analytics import validation_report as vr
from liquidity_lens.analytics.reconcile import ensure_daily_summary
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

SCRIPT = str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py")
DAY = S.DAY.isoformat()
SHORT = f"{S.DAY:%d/%m}"
EXPLAINED = "lệch bằng khoảng hụt total_vol"
UNEXPLAINED = "chưa giải thích được"
GAP = 700


# ------------------------------------------------------------------------------------------------ the sentence
def _table(rows):
    return pd.DataFrame(rows, columns=["day", "n_match", "n_total", "note"])


def _mismatches(rows):
    return pd.DataFrame(rows, columns=["day", "symbol", "diff"])


def _gaps(rows):
    return pd.DataFrame(rows, columns=["day", "symbol", "diff", "gap_shares", "residual"])


def test_a_difference_equal_to_the_gap_is_said_to_be_explained():
    s = v.volume_sentence(_table([("2026-11-02", 14, 15, "")]), _mismatches([("2026-11-02", "AAA", -500)]),
                          _gaps([("2026-11-02", "AAA", -500, 500, 0)]))
    assert f"Phiên 02/11: 14/15 mã khớp đúng; 1 mã {EXPLAINED} đo được." in s and UNEXPLAINED not in s
    assert "khối lượng sàn đã đếm mà dữ liệu thu không có" in s


def test_all_symbols_of_a_day_explained():
    s = v.volume_sentence(_table([("2026-11-02", 0, 2, "")]), _mismatches([("2026-11-02", "AAA", -5), ("2026-11-02", "BBB", -9)]),
                          _gaps([("2026-11-02", "AAA", -5, 5, 0), ("2026-11-02", "BBB", -9, 9, 0)]))
    assert f"Phiên 02/11: 0/2 mã khớp đúng; cả 2 mã {EXPLAINED} đo được." in s and UNEXPLAINED not in s


@pytest.mark.parametrize("gaps", [
    pytest.param(None, id="no-gap-table"),
    pytest.param([("2026-11-02", "AAA", -500, 300, -200)], id="gap-smaller-than-the-difference"),
    pytest.param([("2026-11-02", "AAA", -400, 400, 0)], id="gap-table-of-another-database"),
    pytest.param([("2026-11-03", "AAA", -500, 500, 0)], id="another-day"),
])
def test_without_a_matching_measured_gap_it_stays_unexplained(gaps):
    s = v.volume_sentence(_table([("2026-11-02", 14, 15, "")]), _mismatches([("2026-11-02", "AAA", -500)]), None if gaps is None else _gaps(gaps))
    assert f"Phiên 02/11 lệch (14/15 mã khớp, {UNEXPLAINED})." in s and EXPLAINED not in s


def test_a_partly_explained_day_counts_both():
    s = v.volume_sentence(_table([("2026-11-02", 0, 2, "")]), _mismatches([("2026-11-02", "AAA", -5), ("2026-11-02", "BBB", -9)]),
                          _gaps([("2026-11-02", "AAA", -5, 5, 0)]))
    assert f"Phiên 02/11: 0/2 mã khớp đúng; 1 mã {EXPLAINED} đo được, 1 mã {UNEXPLAINED}." in s


def test_a_day_of_known_loss_keeps_its_note_and_adds_the_measurement():
    note = "mất dữ liệu 13:00–14:18"
    s = v.volume_sentence(_table([("2026-11-02", 0, 1, note)]), _mismatches([("2026-11-02", "AAA", -5)]), _gaps([("2026-11-02", "AAA", -5, 5, 0)]))
    assert f"Phiên 02/11 không khớp do {note}. Cả 1 mã {EXPLAINED} đo được." in s


# ------------------------------------------------------------------------------------------------ from the database and the measured table
def _database(tmp_path):
    """The sample database with a hole in the ticks of AAA: its running total jumps by GAP shares at its last tick, and securitiesSummary has them."""
    path = S.build_sample_db(tmp_path / "s.db")
    conn = sqlite3.connect(path)
    rows = conn.execute("SELECT rowid, qty FROM trade_tick WHERE symbol = 'AAA' ORDER BY ts, rowid").fetchall()
    running = 0
    for rowid, qty in rows:
        running += qty
        conn.execute("UPDATE trade_tick SET total_vol = ? WHERE rowid = ?", (running, rowid))
    conn.execute("UPDATE trade_tick SET total_vol = total_vol + ? WHERE rowid = ?", (GAP, rows[-1][0]))
    ensure_daily_summary(conn)
    conn.execute("INSERT INTO daily_summary (kind, code, trading_date, total_match, fetched_at, raw) VALUES ('symbol', 'AAA', ?, ?, ?, '{}')",
                 (DAY, running + GAP, DAY + "T18:00:00+07:00"))
    conn.commit()
    conn.close()
    return path, running


def _gap_report(path, folder):
    folder.mkdir(parents=True, exist_ok=True)
    conn = tvg.connect_ro(path)
    measured = tvg.reconcile_vs_gaps(conn, DAY).assign(day=DAY)
    conn.close()
    measured.to_csv(folder / vr.FILES["volgaps_reconcile"], index=False, encoding="utf-8-sig")
    return measured


def test_the_mismatches_of_the_database(tmp_path):
    path, ws = _database(tmp_path)
    conn = sqlite3.connect(path)
    assert val.volume_mismatches(conn) == [{"day": DAY, "symbol": "AAA", "diff": -GAP}]
    conn.execute("UPDATE daily_summary SET total_match = ?", (ws,))
    assert val.volume_mismatches(conn) == []
    conn.execute("DROP TABLE daily_summary")
    assert val.volume_mismatches(conn) == []
    conn.close()


def test_the_measured_gap_table_is_loaded_from_the_report_folder(tmp_path):
    path, _ = _database(tmp_path)
    measured = _gap_report(path, tmp_path / "report")
    loaded = vr.load_volume_gaps(tmp_path / "report")
    assert loaded[["symbol", "diff", "gap_shares", "residual"]].to_dict("records") == measured[["symbol", "diff", "gap_shares", "residual"]].to_dict("records")
    assert loaded["residual"].tolist() == [0] and vr.load_volume_gaps(tmp_path / "nothing") is None


def _page(db, report_dir, page, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(vr, "REPORT_DIR", report_dir)
    monkeypatch.setattr(config, "DB_PATH", db)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.session_state["page"] = page
    at.run()
    assert not at.exception
    return "\n".join([e.value for e in at.markdown] + [e.value for e in at.caption])


def test_the_methods_page_says_the_difference_is_the_gap(tmp_path, monkeypatch):
    path, _ = _database(tmp_path)
    _gap_report(path, tmp_path / "report")
    text = _page(path, tmp_path / "report", "Phương pháp & giới hạn", monkeypatch)
    assert f"Phiên {SHORT}: 0/1 mã khớp đúng; cả 1 mã {EXPLAINED} đo được." in text and UNEXPLAINED not in text.split("Đối chiếu tổng cả ngày")[1].split("\n")[0]


def test_the_validation_page_caption_follows_the_report_tables(tmp_path, monkeypatch):
    path, ws = _database(tmp_path)
    report = tmp_path / "report"
    _gap_report(path, report)
    pd.DataFrame([[DAY, 0, 1, ""]], columns=val.VOLUME_RECONCILE_HEADER).to_csv(report / vr.FILES["reconcile_days"], index=False, encoding="utf-8-sig")
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    vr.reconcile_by_symbol(conn).rename(columns=vr.VI).to_csv(report / vr.FILES["reconcile_symbol"], index=False, encoding="utf-8-sig")
    conn.close()
    text = _page(path, report, "Kiểm chứng dữ liệu", monkeypatch)
    assert "chỉ 15 mã mỗi ngày" in text and f"Phiên {SHORT}: 0/1 mã khớp đúng; cả 1 mã {EXPLAINED} đo được." in text
    assert "Ngày 20/11 không khớp" not in text


def test_the_exported_report_explains_the_mismatched_sessions():
    table, mismatches = vr.load_reconcile(vr.REPORT_DIR)
    sentence = v.volume_sentence(table, mismatches, vr.load_volume_gaps(vr.REPORT_DIR))
    for short in ("25/11", "26/11"):
        part = sentence.split(f"Phiên {short}", 1)[1].split("Phiên ")[0]
        assert EXPLAINED in part and UNEXPLAINED not in part, short
    assert "Phiên 20/11 không khớp do mất dữ liệu 13:00–14:18." in sentence and UNEXPLAINED not in sentence
