"""Smoke tests of the Streamlit script: it must render without raising on a normal, an empty and a missing database.

Uses SAMPLE DATA (tests/fixtures/sample_db.py, invented symbols). Not a UI test of look and feel.
"""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from liquidity_lens import config  # noqa: E402
from liquidity_lens.data.store import init_db  # noqa: E402
from tests.fixtures import sample_db as S  # noqa: E402

SCRIPT = str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py")


@pytest.fixture(scope="module")
def sample_path(tmp_path_factory):
    return str(S.build_sample_db(tmp_path_factory.mktemp("app") / "sample.db"))


@pytest.fixture(autouse=True)
def _never_use_the_default_database(monkeypatch, tmp_path):
    """The sidebar default is config.DB_PATH (the live collector database): point it at a temp path in every test."""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "unset.db")


def _app(db_path: str) -> AppTest:
    config.DB_PATH = Path(db_path)                  # restored by monkeypatch at teardown
    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.run()
    assert at.sidebar.text_input[0].value == str(Path(db_path))
    return at


def _text(at: AppTest) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning]
    parts += [e.value for e in at.error] + [e.value for e in at.success] + [e.value for e in at.caption]
    return "\n".join(parts)


def test_ranking_page_renders_with_required_content(sample_path):
    at = _app(sample_path)
    assert not at.exception
    text = _text(at)
    assert "Liquidity Lens" in [t.value for t in at.title]
    assert "Mục tiêu" in text and "Đối tượng" in text
    assert "Kết nối dữ liệu" in text
    labels = [m.label for m in at.metric]
    assert "Dữ liệu cập nhật gần nhất" in labels and len([m for m in labels if m != "Dữ liệu cập nhật gần nhất"]) >= 3
    assert len(at.get("plotly_chart")) >= 2
    assert len(at.sidebar.selectbox) >= 3            # day, board, symbol
    assert "không phải khuyến nghị đầu tư" in text


def test_symbol_page_renders(sample_path):
    at = _app(sample_path)
    at.sidebar.radio[0].set_value("Chi tiết mã").run()
    assert not at.exception
    assert len(at.get("plotly_chart")) >= 2           # minute series + order book
    assert any("Snapshot lúc" in e.value for e in at.markdown)


def test_alerts_page_renders_episodes_and_provisional_label(sample_path):
    at = _app(sample_path)
    at.sidebar.radio[0].set_value("Cảnh báo").run()
    assert not at.exception
    text = _text(at)
    assert "ngưỡng tạm thời, hiệu chỉnh trong mẫu" in text
    assert "volume tăng bất thường" in text
    assert len(at.dataframe) >= 2                     # thresholds + episodes
    at.radio[0].set_value("Từng cảnh báo").run()
    assert not at.exception


def test_missing_database_shows_error_and_no_numbers(tmp_path):
    at = _app(str(tmp_path / "missing.db"))
    assert not at.exception
    assert any("Không mở được cơ sở dữ liệu" in e.value for e in at.error)
    assert len(at.metric) == 0 and len(at.get("plotly_chart")) == 0
    assert not (tmp_path / "missing.db").exists()


def test_not_a_database_shows_error(tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_text("not sqlite" * 200)
    at = _app(str(bad))
    assert not at.exception
    assert any("Không mở được" in e.value or "Lỗi khi đọc" in e.value for e in at.error)
    assert len(at.get("plotly_chart")) == 0


def test_empty_database_says_there_is_no_data(tmp_path):
    path = tmp_path / "empty.db"
    init_db(path).close()
    at = _app(str(path))
    assert not at.exception
    assert any("chưa có dữ liệu" in e.value.lower() for e in at.info)
    assert len(at.get("plotly_chart")) == 0
