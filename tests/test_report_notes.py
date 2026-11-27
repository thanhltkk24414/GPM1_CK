"""Two small notes: the validation page names the sessions of the stored z-score comparison table (read from the table), and the README of the
data sample runs the dashboard on localhost and describes its status bar. Files only: no database, no network."""
from pathlib import Path

import pandas as pd

from liquidity_lens.analytics import validation_report as vr
from liquidity_lens.app import view_logic as v

SCRIPT = Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py"


# ------------------------------------------------------------------------------------------------ the z-score comparison table names its sessions
def test_the_z_score_note_names_the_sessions_of_the_table():
    table = pd.DataFrame({"Ngày": ["2026-11-02", "2026-11-03", "2026-11-03", "calibration 2026-11-02"]})
    note = v.zscore_days_note(table)
    assert "02/11 và 03/11" in note and "ngưỡng của bảng hiệu chỉnh trên 02/11" in note and "chưa tính lại cho phiên khác" in note
    assert v.zscore_days_note(None) == "" and v.zscore_days_note(table.iloc[0:0]) == ""


def test_the_validation_page_shows_the_sessions_of_the_exported_z_score_table():
    frames, _ = vr.load_report(vr.REPORT_DIR)
    note = v.zscore_days_note(frames["zscore"])
    assert "18/11, 19/11, 20/11 và 23/11" in note
    src = SCRIPT.read_text(encoding="utf-8")
    assert 'v.zscore_days_note(frames.get("zscore"))' in src


# ------------------------------------------------------------------------------------------------ the sample's own README
def test_the_sample_readme_runs_the_dashboard_on_localhost():
    from liquidity_lens.analytics import data_sample as ds
    command = "streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost"
    generated = ds._readme(ds.SampleResult(symbols=["AAA"], counts={"trade_tick": 1}, size_bytes=1, by_board={"HOSE": 1}, days=("2026-11-18",)))
    committed = (Path(__file__).resolve().parents[1] / "data_sample" / "README.md").read_text(encoding="utf-8")
    for text in (generated, committed):
        assert command in text and "DB mẫu: không có luồng trực tiếp" in text and "báo chưa có dữ liệu mới" not in text
