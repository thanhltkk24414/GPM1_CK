"""The README commands exist and accept the flags it shows; the data dictionary matches the real schema column by column.

Nothing here runs a collector, reads credentials or touches the network: scripts are only started with --help.
"""
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.data import schema
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
DICT_PATH = ROOT / "docs" / "data_dictionary.md"


# ------------------------------------------------------------------------------------------ README commands
def _commands():
    out = []
    for block in re.findall(r"```[a-zA-Z]*\n(.*?)```", README, re.S):
        for raw in block.splitlines():
            line = raw.split("  #")[0].strip()
            if line and not line.startswith("#"):
                out.append(line)
    return out


COMMANDS = _commands()
SCRIPT_LINES = [c for c in COMMANDS if re.match(r"python\s+scripts/\w+\.py", c)]
FLAG = re.compile(r"--[a-z][a-z-]*")


def _help(argv):
    r = subprocess.run([sys.executable, *argv, "--help"], capture_output=True, text=True, encoding="utf-8", timeout=90, cwd=ROOT)
    assert r.returncode == 0, (argv, r.stderr[-300:])
    return r.stdout


def test_readme_names_every_required_command():
    joined = "\n".join(COMMANDS)
    for needle in ("liquidity_lens.collector.main", "scripts/load_symbol_board.py", "scripts/materialize.py", "scripts/reconcile_run.py",
                   "scripts/export_report_tables.py", "streamlit run src/liquidity_lens/app/dashboard.py", "pytest", "pip install -e"):
        assert needle in joined, needle


@pytest.mark.parametrize("line", SCRIPT_LINES)
def test_readme_script_commands_exist_and_accept_the_flags_shown(line):
    script = re.match(r"python\s+(scripts/\w+\.py)", line).group(1)
    assert (ROOT / script).is_file(), script
    help_text = _help([script])
    for flag in FLAG.findall(line):
        assert flag in help_text, f"{script} has no {flag}"


@pytest.mark.parametrize("line", [c for c in COMMANDS if c.startswith("python -m liquidity_lens.")])
def test_readme_module_commands_exist_and_accept_the_flags_shown(line):
    module = re.match(r"python\s+-m\s+([\w.]+)", line).group(1)
    path = ROOT / "src" / Path(*module.split(".")).with_suffix(".py")
    assert path.is_file(), module
    help_text = _help(["-m", module])
    for flag in FLAG.findall(line):
        assert flag in help_text, f"{module} has no {flag}"


def test_readme_streamlit_target_and_pip_extras_exist():
    for line in COMMANDS:
        m = re.match(r"streamlit\s+run\s+(\S+)", line)
        if m:
            assert (ROOT / m.group(1)).is_file(), m.group(1)
        m = re.search(r'pip\s+install\s+-e\s+"\.\[([^\]]+)\]"', line)
        if m:
            extras = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
            assert {e.strip() for e in m.group(1).split(",")} <= set(extras)


def test_pyproject_requires_the_python_version_the_readme_states():
    stated = re.search(r"[Cc]ần Python từ (3\.\d+)", README).group(1)
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["requires-python"] == f">={stated}"


def test_readme_relative_links_exist():
    for target in re.findall(r"\]\(([^)#\s]+)\)", README):
        if not re.match(r"[a-z]+://", target):
            assert (ROOT / target).exists(), target


def test_readme_states_the_required_notices_and_has_no_secret():
    for needle in ("không phải khuyến nghị đầu tư", "không dự báo giá", "bằng chứng thao túng", "Trading API", "SSI_API_KEY", "SSI_API_SECRET",
                   "tests/fixtures", "data_sample", "dữ liệu mẫu", "[Kiểm tra]", "Asia/Ho_Chi_Minh", ".env.example", "docs/data_dictionary.md",
                   "Hạn chế"):
        assert needle in README, needle
    for value in re.findall(r"SSI_API_(?:KEY|SECRET)=(\S*)", README):
        assert value == "" or value.startswith("<"), "a value after SSI_API_KEY= or SSI_API_SECRET= must be a <placeholder>"
    assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}", README)
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^SSI_API_KEY=\s*$", example, re.M) and re.search(r"^SSI_API_SECRET=\s*$", example, re.M)


# ------------------------------------------------------------------------------------------ data dictionary
def _sections():
    text = DICT_PATH.read_text(encoding="utf-8")
    parts = re.split(r"^## ", text, flags=re.M)[1:]
    out = {}
    for part in parts:
        m = re.match(r"`(\w+)`", part)
        if m:
            cols = set()
            for row in part.splitlines():
                if row.startswith("|") and not row.startswith("| ---") and not row.startswith("| Cột"):
                    first = row.split("|")[1]
                    cols |= set(re.findall(r"`(\w+)`", first))
            out[m.group(1)] = (part, cols)
    return out


@pytest.fixture(scope="module")
def real_schema(tmp_path_factory):
    conn = init_db(tmp_path_factory.mktemp("dd") / "d.db")
    save_symbol_board(conn, {"AAA": "HOSE"})
    rc.ensure_daily_summary(conn)
    tables = {r[0]: [c[1] for c in conn.execute(f"PRAGMA table_info({r[0]})")]
              for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    conn.close()
    return tables


def test_dictionary_covers_every_table_and_column_and_nothing_stale(real_schema):
    sections = _sections()
    assert set(real_schema) == set(schema.TABLES) | {"symbol_board", "daily_summary"}
    assert set(real_schema) <= set(sections), set(real_schema) - set(sections)
    for table, columns in real_schema.items():
        documented = sections[table][1]
        assert documented == set(columns), f"{table}: missing {set(columns) - documented}, stale {documented - set(columns)}"


def test_dictionary_classifies_tables_and_marks_derived_ones_as_recomputable():
    sections = _sections()
    for t in ("raw_message", "trade_tick", "book_snapshot", "session_flag", "collector_events"):
        assert "dữ liệu thu" in sections[t][0], t
    for t in ("metrics_1m", "alerts"):
        assert "dẫn xuất" in sections[t][0] and "tính lại" in sections[t][0] and "materialize" in sections[t][0], t
    assert "securitiesSummary" in sections["daily_summary"][0] and "fetched_at" in sections["daily_summary"][0]
    assert "load_symbol_board" in sections["symbol_board"][0]


def test_dictionary_states_conventions_and_known_defects():
    text = DICT_PATH.read_text(encoding="utf-8")
    for needle in ("Asia/Ho_Chi_Minh", "+07:00", "VND", "số nguyên", "[Kiểm tra]", "book_snapshot.session_flag", "cờ HOSE", "cờ hiệu dụng",
                   "market_ref", "100%", "spread_ticks", "n_bids", "10 mức", "tính lại", "Trading API"):
        assert needle in text, needle
