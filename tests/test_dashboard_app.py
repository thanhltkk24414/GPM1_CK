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
    if at.session_state["charts_deferred_once"] if "charts_deferred_once" in at.session_state else False:
        at.run()                                  # the charts of the ranking page come one second after the first paint (a timer fragment): this run stands for it
    assert at.sidebar.text_input[0].value == str(Path(db_path))
    return at


def _text(at: AppTest) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning]
    parts += [e.value for e in at.error] + [e.value for e in at.success] + [e.value for e in at.caption]
    for block in (at, at.sidebar):                               # st.html pieces: top bar, KPI row, tables, logo
        parts += [getattr(e, "value", None) or e.proto.body for e in block.get("html")]
    return "\n".join(parts)


def _cards(at: AppTest) -> int:
    html = [getattr(e, "value", None) or e.proto.body for e in at.get("html")]
    return sum(m.count('class="ll-kpi"') + m.count('class="ll-kpi ll-kpi-hero"') for m in html) + sum(m.value.count('class="ll-kpi') for m in at.markdown)


def test_ranking_page_renders_with_required_content(sample_path):
    at = _app(sample_path)
    assert not at.exception
    text = _text(at)
    assert 'class="ll-topbar"' in text and "Liquidity Lens" in text                       # top bar (session, status, last update) and the logo in the sidebar
    assert "Mục tiêu" in text and "Đối tượng" in text                                       # inside the expander at the bottom
    assert "phiên 18/11/2026" in text and "Dữ liệu lịch sử" in text and "Cập nhật gần nhất" in text
    assert _cards(at) >= 3                                       # aggregate KPI cards (HTML)
    assert len(at.get("plotly_chart")) >= 2
    assert len(at.get("button_group")) == 2                      # board segmented control and quick-filter pills
    assert len(at.dataframe) == 1                                # the full table with row selection sits in an expander; the main table is HTML
    assert "không phải khuyến nghị đầu tư" in text


def test_board_filter_limits_the_table(sample_path):
    at = _app(sample_path)
    assert set(at.dataframe[0].value["symbol"]) == {"AAA", "HHH", "UUU"}
    at.get("button_group")[0].set_value("HNX").run()
    assert not at.exception and set(at.dataframe[0].value["symbol"]) == {"HHH"}


def test_quick_filter_with_no_match_says_so(sample_path):
    at = _app(sample_path)
    at.get("button_group")[1].set_value("tight").run()           # spread < 15 bps: the sample spreads are about 48 bps
    assert not at.exception and len(at.dataframe) == 0
    assert any("Không có mã nào khớp bộ lọc nhanh" in e.value for e in at.info)


def test_deep_link_opens_the_symbol_dialog(sample_path):
    config.DB_PATH = Path(sample_path)
    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.query_params["ma"] = "hhh"                                # lower case is accepted and normalised
    at.run()
    assert not at.exception
    assert {c.key for c in at.get("plotly_chart")} >= {"series_dialog", "book_dialog"}      # the dialog's series and book; the 2 ranking charts come one second later (timer)
    assert at.session_state["_deep_link_opened"] == ("2026-11-18", "HHH")


def test_unknown_symbol_in_the_address_is_ignored(sample_path):
    config.DB_PATH = Path(sample_path)
    at = AppTest.from_file(SCRIPT, default_timeout=60)
    at.query_params["ma"] = "ZZZ"
    at.run()
    at.run()                                                     # see above: the charts of the second run
    assert not at.exception and len(at.get("plotly_chart")) == 2 and "_deep_link_opened" not in at.session_state      # the two ranking charts (sparklines are images now)


def test_session_replay_shows_replay_cards_when_switched_on(sample_path):
    at = _app(sample_path)
    assert not any("Giờ phát lại" in m.value for m in at.markdown)
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert any("Giờ phát lại" in m.value and "Khối lượng tích lũy" in m.value for m in at.markdown)
    at.toggle[0].set_value(False).run()
    assert not any("Giờ phát lại" in m.value for m in at.markdown)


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
    assert _cards(at) >= 3                            # alert KPI cards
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
