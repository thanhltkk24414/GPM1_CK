"""Official calibration of the alert thresholds on four sessions (decided 25/11/2026): the dates in config, the text of the methods page and design.md
(including the relaxation of the "reconciliation matches" condition for 25/11 and the incident of 25/11). Strings and files only."""
import re
from pathlib import Path

from liquidity_lens import config
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
DESIGN = (ROOT / "docs" / "design.md").read_text(encoding="utf-8")
OFFICIAL = ("2026-11-18", "2026-11-19", "2026-11-23", "2026-11-25")


def test_config_calibrates_on_the_four_official_sessions():
    assert config.CALIBRATION_DATES == OFFICIAL
    assert len(config.CALIBRATION_DATES) >= config.THRESHOLD_FINAL_MIN_SESSIONS
    src = (ROOT / "src" / "liquidity_lens" / "config.py").read_text(encoding="utf-8")
    assert "official" in src.lower() and "26/11" in src


def test_methods_page_says_the_calibration_is_official_on_four_sessions_with_25_11_in_sample():
    text = v.methods_markdown()
    assert "hiệu chỉnh chính thức" in text and "4 phiên" in text and "18, 19, 23 và 25/11" in text
    assert "25/11" in text and "trong mẫu" in text and "chưa đánh giá ngoài mẫu; đánh giá từ 26/11" in text.lower()
    assert "nới lỏng" in text and "0/15" in text                       # the relaxation is stated, 25/11 is not described as matching
    assert "Ngưỡng hiện là tạm thời" not in text and "sẽ được hiệu chỉnh chính thức" not in text


def test_design_md_records_the_official_calibration_and_the_relaxed_condition():
    assert 'CALIBRATION_DATES` **không đổi**' not in DESIGN and 'vẫn `("2026-11-18",)`' not in DESIGN
    sec = DESIGN.split("### 2.1")[1].split("### 2.2")[0]
    assert "chính thức" in sec and "4 phiên" in sec and "2026-11-25" in sec or "25/11" in sec
    assert "nới lỏng" in DESIGN and "0/15" in DESIGN and "không viết là 25/11 khớp" not in DESIGN
    assert re.search(r"loại[^.\n]{0,80}13:00[^.\n]{0,20}13:05", DESIGN) and "0,000%" in DESIGN                  # the exclusion check of the 13:00-13:05 bars
    assert "0,58%" in DESIGN                                                                                   # and the wider 13:00-13:35 stress check
    for number in ("2,5127", "3,9878", "1,4848", "2,4823", "2,4567", "7,6052"):
        assert number in DESIGN, number


def test_design_md_has_the_incident_section_of_25_11():
    m = re.search(r"^## (\d+)\. Sự cố 2026-11-25[^\n]*\n(.*?)(?=^## \d+\. |\Z)", DESIGN, flags=re.S | re.M)
    assert m, "no section 'Sự cố 2026-11-25'"
    body = m.group(2)
    for must in ("nhàn rỗi", "nghỉ trưa", "90 giây", "13:00:00", "13:01:42", "LO", "session_flag", "tầng phân tích", "total_vol", "độ lệch đồng hồ",
                 "14:03", "không làm lệch thanh phút", "0/15", "5.505.100", "456.700"):
        assert must.lower() in body.lower(), must
    assert "[Kiểm tra]" in body
