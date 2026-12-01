"""scripts/make_submission.py: what goes into the zip, what stays out, and the scan for keys and tokens.

Everything is built in a temporary fake project tree with INVENTED file contents; no real key is used anywhere in these tests.
"""
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from liquidity_lens import submission as sub

ROOT = Path(__file__).resolve().parents[1]
STEM = "K244141644_LeTranKimThanh_SSIAPI_FinTech"
_PIECE = "abcd1234" + "efgh5678" + "ijkl9012" + "mnop3456"      # invented; looks like a key only once assembled
_PIECE = "abcd1234" + "efgh5678" + "ijkl9012" + "mnop3456"      # invented, looks like a key only once assembled


def _write(root: Path, rel: str, data: bytes | str = "x") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    keep = ["src/liquidity_lens/a.py", "src/liquidity_lens/app/dashboard.py", "tests/test_a.py", "tests/fixtures/f.py", "scripts/run.py",
            "docs/design.md", "docs/ui-prototype/README.md", "docs/ui-screenshots/01.png", "README.md", "pyproject.toml", ".env.example",
            "all3.txt", "hose_all.txt", "hnx_all.txt", "upcom_all.txt", "watchlist.txt", ".streamlit/config.toml",
            "reports/tables_2026-11-20/report_tables.md", "reports/tables_2026-11-21/report_tables.md", "reports/tables_2026-11-21/01.csv",
            "data_sample/README.md", "data_sample/symbols.txt", "data_sample/liquidity_lens_sample.db"]
    drop = [".env", ".git/config", ".venv/lib/x.py", "src/liquidity_lens/__pycache__/a.cpython-313.pyc", "tests/__pycache__/t.pyc",
            "data/liquidity_lens.db", "data/liquidity_lens.db-wal", "data/liquidity_lens.db-shm", "data/other.db", "docs/old.db",
            "backup/liquidity_lens_20261120_before_materialize.db", "scripts/copy.db", "scratch/measure.py", ".vscode/settings.json",
            "reports/gaps_2026-11-20.md", "reports/tables_2026-11-20/01.csv", "CLAUDE.md", "src/node_modules/x.js", ".pytest_cache/v/x",
            "src/liquidity_lens.egg-info/PKG-INFO", "src/liquidity_lens.egg-info/SOURCES.txt"]
    for rel in keep + drop:
        _write(root, rel, "# nothing secret here\n" if rel.endswith((".py", ".md", ".toml", ".txt", ".csv")) else "x")
    _write(root, ".env.example", "SSI_API_KEY=\nSSI_API_SECRET=")
    return root, keep, drop


def test_the_zip_has_the_required_name_and_a_single_top_folder(project, tmp_path):
    root, keep, _ = project
    out = tmp_path / "out" / "submission"
    zp = sub.build_zip(root, out)
    assert zp == out / f"{STEM}.zip"
    names = zipfile.ZipFile(zp).namelist()
    assert names and all(n.startswith(STEM + "/") for n in names)


def test_what_is_included_and_what_is_excluded(project, tmp_path):
    root, keep, drop = project
    zp = sub.build_zip(root, tmp_path / "out")
    names = {n.split("/", 1)[1] for n in zipfile.ZipFile(zp).namelist()}
    for rel in keep:
        if rel.startswith("reports/tables_2026-11-20/"):
            continue                                                                          # only the newest table folder is shipped
        assert rel in names, rel
    for rel in drop:
        assert rel not in names, rel
    assert not any(n.endswith((".pyc", "-wal", "-shm")) or "__pycache__" in n or n.startswith((".git/", ".venv/")) for n in names)
    assert [n for n in names if n.endswith(".db")] == ["data_sample/liquidity_lens_sample.db"]   # no other database, whatever its folder


def test_only_the_newest_report_tables_folder_is_shipped(project, tmp_path):
    root, _, _ = project
    names = zipfile.ZipFile(sub.build_zip(root, tmp_path / "out")).namelist()
    assert any("reports/tables_2026-11-21/" in n for n in names) and not any("reports/tables_2026-11-20/" in n for n in names)


def test_the_internal_checklist_stays_in_the_repository_and_out_of_the_zip(project, tmp_path):
    root, _, _ = project
    _write(root, "docs/submission_checklist.md", "# to do\n")
    names = {n.split("/", 1)[1] for n in zipfile.ZipFile(sub.build_zip(root, tmp_path / "out")).namelist()}
    assert "docs/submission_checklist.md" not in names and "docs/design.md" in names
    assert (root / "docs" / "submission_checklist.md").is_file()


def test_the_readme_names_the_folder_the_zip_unpacks_to():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"`{STEM}`" in readme and sub.ZIP_STEM == STEM


def test_output_inside_the_repository_is_refused(project):
    assert "watchlist_all.csv" not in sub.INCLUDE_FILES          # an output of build_watchlist, not part of the project
    root, _, _ = project
    with pytest.raises(sub.OutputInsideProject):
        sub.build_zip(root, root / "submission")


def test_rebuilding_replaces_the_zip_and_never_changes_the_project(project, tmp_path):
    root, keep, _ = project
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    out = tmp_path / "out"
    first = sub.build_zip(root, out)
    second = sub.build_zip(root, out)
    assert first == second and len(list(out.glob("*.zip"))) == 1
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before


# ------------------------------------------------------------------------------------------ scan
def test_scan_finds_assignments_tokens_and_known_values_and_reports_no_value(project, tmp_path):
    root, _, _ = project
    _write(root, "scripts/leak1.py", 'SSI_API_SECRET = "' + _PIECE + '"\n')                    # built at run time: this file must not look like a leak
    _write(root, "docs/leak2.md", "Authorization: Bearer " + _PIECE + "abcdefgh\n")
    _write(root, "docs/leak3.md", ".".join(["eyJhbGciOiJIUzI1NiJ9", "eyJzdWIiOiIxMjM0NTY3ODkwIn0", "dozjgNryP4J3jVmNHl0w5N"]) + "\n")
    _write(root, "data_sample/liquidity_lens_sample.db", b"\x00\x01binary KNOWNSECRETVALUE-9f8e7d6c5b4a\x02")
    zp = sub.build_zip(root, tmp_path / "out", check=False)
    hits = sub.scan_zip(zp, known_values=["KNOWNSECRETVALUE-9f8e7d6c5b4a"])
    where = {h.member.split("/", 1)[1] for h in hits}
    assert {"scripts/leak1.py", "docs/leak2.md", "docs/leak3.md", "data_sample/liquidity_lens_sample.db"} <= where
    assert "KNOWNSECRET" not in repr(hits) and "abcd1234" not in repr(hits)                  # names and rules only, never the value


def test_scan_ignores_empty_assignments_and_obvious_placeholders(project, tmp_path):
    root, _, _ = project
    _write(root, "README.md", "SSI_API_KEY=\nSSI_API_SECRET=<điền vào>\napiKey: your-key-here\n$env:SSI_API_KEY = ''\n")
    zp = sub.build_zip(root, tmp_path / "out", check=False)
    assert sub.scan_zip(zp) == []


def test_a_hit_stops_the_build_and_leaves_no_zip(project, tmp_path):
    root, _, _ = project
    _write(root, "scripts/leak.py", 'API_KEY = "' + _PIECE + '"\n')
    out = tmp_path / "out"
    with pytest.raises(sub.SecretsFound) as exc:
        sub.build_zip(root, out)
    assert exc.value.hits and not list(out.glob("*.zip"))


def test_env_values_of_the_machine_are_searched_without_being_printed(project, tmp_path, monkeypatch):
    root, _, _ = project
    monkeypatch.setenv("SSI_API_SECRET", "S3cretFromTheEnvironment-123456")
    _write(root, "docs/oops.md", "pasted: S3cretFromTheEnvironment-123456\n")
    with pytest.raises(sub.SecretsFound) as exc:
        sub.build_zip(root, tmp_path / "out", env_files=())
    assert "S3cretFromTheEnvironment" not in str(exc.value) and "S3cretFromTheEnvironment" not in repr(exc.value.hits)


def test_cli_dry_run_lists_files_and_size_and_writes_in_the_given_folder(project, tmp_path):
    root, _, _ = project
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "make_submission.py"), "--root", str(root), "--out", str(out)],
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert f"{STEM}.zip" in r.stdout and "KB" in r.stdout or "MB" in r.stdout
    assert "src/liquidity_lens/a.py" in r.stdout and "quét khóa" in r.stdout.lower()
    assert (out / f"{STEM}.zip").is_file()
