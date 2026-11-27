"""The validation page reads docs/validation/: it must show the tables exported for the report (reports/tables_2026-11-26/), including the
out-of-sample session of 26/11, and it must cope with a report that carries no generation time. Numbers are compared with the exported
files, never typed here. Files only: no database, no network."""
import json
from pathlib import Path

from liquidity_lens.analytics import validation_report as vr

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "reports" / "tables_2026-11-26"
DAY = "2026-11-26"


def _rows(frame, day):
    return frame[frame["Ngày"] == day].astype(str).to_numpy().tolist()


def test_the_page_report_covers_every_exported_day_including_26_11():
    _, meta = vr.load_report(vr.REPORT_DIR)
    exported = json.loads((EXPORT / "validation" / "validation_meta.json").read_text(encoding="utf-8"))
    assert DAY in meta["days"] and meta["days"] == exported["days"]


def test_the_page_tables_show_the_exported_numbers_of_26_11():
    shown, _ = vr.load_report(vr.REPORT_DIR)
    exported, _ = vr.load_report(EXPORT / "validation")
    for name in ("coverage_board", "coverage_symbol", "gaps", "quality", "reconcile_days", "reconcile_symbol", "ticks"):
        assert _rows(shown[name], DAY) == _rows(exported[name], DAY), name
    assert shown["ticks_raw"].astype(str).to_numpy().tolist() == exported["ticks_raw"].astype(str).to_numpy().tolist()      # per board over all days
    for name in ("coverage_board", "quality", "reconcile_days", "reconcile_symbol"):
        assert _rows(shown[name], DAY), name                                                    # and they are not empty


def test_the_page_total_vol_gap_tables_show_the_exported_numbers_of_26_11():
    shown, _ = vr.load_report(vr.REPORT_DIR)
    for name, file in (("volgaps_board", "total_vol_gaps_by_board.csv"), ("volgaps_reconcile", "total_vol_gaps_reconcile.csv")):
        exported = vr.volgaps_vietnamese(name, vr.pd.read_csv(EXPORT / "total_vol_gaps" / file, encoding="utf-8-sig"))
        got = _rows(shown[name], DAY)
        assert got and got == _rows(vr._display(exported), DAY), name


def test_source_text_names_the_database_and_the_time_only_when_there_is_one():
    assert vr.source_text({"generated_at": "2026-11-18T16:00:00+07:00", "database": "a.db"}) == "tạo lúc 2026-11-18T16:00:00+07:00 từ a.db"
    assert vr.source_text({"database": "a.db"}) == "từ a.db"
    assert vr.source_text({"database": "a.db"}, mark="`") == "từ `a.db`"
    assert vr.source_text({}) == "từ ?"


def test_the_summary_of_a_report_without_a_generation_time_does_not_claim_one(tmp_path):
    text = vr.summary_markdown(tmp_path, {"database": "a.db", "days": [DAY]})
    assert f"Từ `a.db`; các ngày: {DAY}." in text and "Tạo lúc" not in text


def test_the_page_caption_uses_the_source_text():
    src = (ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py").read_text(encoding="utf-8")
    assert "vr.source_text(meta)" in src and "Báo cáo tạo lúc" not in src
