"""The methods page states the out-of-sample evaluation from the exported tables 13 and 05 (reports/tables*/), never from typed numbers.
SAMPLE frames: invented numbers, only the column names of the real exports. Files only: no database, no network."""
from pathlib import Path

import pandas as pd

from liquidity_lens.analytics import validation_report as vr
from liquidity_lens.app import labels
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
CAL = "2026-11-02, 2026-11-04"
T13 = "13_vuot_nguong_theo_san.csv"
T05 = "05_canh_bao.csv"
WATCH, ALERT = "Tỷ lệ |z| >= WATCH", "Tỷ lệ |z| >= ALERT"
SHARE = "Tỉ lệ thanh có ít nhất một cảnh báo"
MEAN = "TB hiệu chỉnh"


def _t13(days):
    """days: {day: (label, watch, alert)}; every metric gets the same numbers plus an offset, one extra board row that must be ignored."""
    rows = []
    for day, (label, watch, alert) in days.items():
        for i, metric in enumerate(("obi3", "spread_bps", "volume")):
            rows.append({"Ngày": day, "Sàn": "tất cả", "Chỉ số": metric, WATCH: watch + i / 100, ALERT: alert + i / 1000, "Trong mẫu / ngoài mẫu": label, "Ngày hiệu chỉnh ngưỡng": CAL})
            rows.append({"Ngày": day, "Sàn": "HOSE", "Chỉ số": metric, WATCH: 0.99, ALERT: 0.99, "Trong mẫu / ngoài mẫu": label, "Ngày hiệu chỉnh ngưỡng": CAL})
    return pd.DataFrame(rows)


def _t05(shares):
    return pd.DataFrame([{"Ngày": d, "Chỉ số": "tất cả", SHARE: s} for d, s in shares.items()]
                        + [{"Ngày": d, "Chỉ số": "obi3", SHARE: float("nan")} for d in shares])


DAYS = {"2026-11-02": ("trong mẫu", 0.05, 0.01), "2026-11-03": ("ngoài mẫu", 0.50, 0.40), "2026-11-04": ("trong mẫu", 0.05, 0.01),
        "2026-11-05": ("ngoài mẫu", 0.0412, 0.0083), MEAN: ("trung bình các ngày hiệu chỉnh", 0.05, 0.01)}
SHARES = {"2026-11-02": 0.0611, "2026-11-03": 0.9, "2026-11-04": 0.0655, "2026-11-05": 0.0777}


def test_the_sentence_takes_its_numbers_from_the_two_tables():
    s = v.out_of_sample_sentence(_t13(DAYS), _t05(SHARES), "reports/tables_x")
    assert "chỉ có 1 phiên (05/11)" in s
    assert "OBI3 4,12% / 0,83% (5,00% / 1,00%)" in s and "spread 5,12% / 0,93% (6,00% / 1,10%)" in s and "volume 6,12% / 1,03% (7,00% / 1,20%)" in s
    assert "ít nhất một cảnh báo: 7,77% (các phiên hiệu chỉnh: 6,11%–6,55%)" in s
    assert "chưa đủ để kết luận" in s and "reports/tables_x" in s
    assert "03/11" not in s and "50,00%" not in s and "99,00%" not in s            # a day before the last calibration session is not an evaluation day; boards are not mixed in
    assert "kiểm định" not in s and "xác nhận" not in s


def test_two_out_of_sample_sessions_are_counted_and_listed():
    days = dict(DAYS, **{"2026-11-06": ("ngoài mẫu", 0.06, 0.02)})
    s = v.out_of_sample_sentence(_t13(days), _t05(dict(SHARES, **{"2026-11-06": 0.08})), "reports/tables_x")
    assert "có 2 phiên (05/11 và 06/11)" in s and "chỉ có 1" not in s and "Phiên 05/11" in s and "Phiên 06/11" in s


def test_without_tables_or_an_evaluation_day_the_short_note_is_used():
    assert v.out_of_sample_sentence(None, None, "") == labels.OUT_OF_SAMPLE_NOTE
    in_sample = {k: DAYS[k] for k in ("2026-11-02", "2026-11-03", "2026-11-04", MEAN)}
    assert v.out_of_sample_sentence(_t13(in_sample), _t05(SHARES), "x") == labels.OUT_OF_SAMPLE_NOTE


def test_the_note_names_the_single_session_and_no_longer_says_not_evaluated():
    note = labels.OUT_OF_SAMPLE_NOTE
    assert "ngoài mẫu mới có 1 phiên (26/11)" in note and "chưa đủ để kết luận" in note and "Chưa đánh giá ngoài mẫu" not in note
    assert note in v.methods_markdown() and "Chưa đánh giá ngoài mẫu" not in v.methods_markdown()


def test_the_methods_text_shows_the_given_sentence():
    text = v.methods_markdown(out_of_sample="CAU-NGOAI-MAU.")
    assert "- CAU-NGOAI-MAU." in text and labels.OUT_OF_SAMPLE_NOTE not in text and "{OUT_OF_SAMPLE}" not in text


def test_the_loader_reads_the_newest_folder_that_has_both_tables(tmp_path):
    for folder, mark in (("tables_2026-11-05", 1), ("tables_2026-11-06", 2), ("tables_2026-11-07", 3)):
        d = tmp_path / "reports" / folder
        d.mkdir(parents=True)
        _t13(DAYS).assign(mark=mark).to_csv(d / T13, index=False, encoding="utf-8-sig")
        if mark != 3:                                                                          # the newest folder lacks table 05
            _t05(SHARES).to_csv(d / T05, index=False, encoding="utf-8-sig")
    t13, t05, source = vr.load_out_of_sample(tmp_path)
    assert source == "reports/tables_2026-11-06" and set(t13["mark"]) == {2} and not t05.empty
    assert vr.load_out_of_sample(tmp_path / "nothing") == (None, None, "")


def test_the_page_shows_the_numbers_of_the_exported_tables_of_26_11():
    t13, t05, source = vr.load_out_of_sample(ROOT)
    assert source == "reports/tables_2026-11-26"
    sentence = v.out_of_sample_sentence(t13, t05, source)
    raw = pd.read_csv(ROOT / source / T13, encoding="utf-8-sig")
    row = raw[(raw["Ngày"] == "2026-11-26") & (raw["Sàn"] == "tất cả") & (raw["Chỉ số"] == "spread_bps")].iloc[0]
    expected = "spread " + " / ".join(f"{100 * row[c]:.2f}".replace(".", ",") + "%" for c in (WATCH, ALERT))
    assert "chỉ có 1 phiên (26/11)" in sentence and expected in sentence and "20/11" not in sentence
    src = (ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py").read_text(encoding="utf-8")
    assert "v.out_of_sample_sentence(*vr.load_out_of_sample())" in src
