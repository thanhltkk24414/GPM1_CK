"""Builds the submission zip (scripts/make_submission.py) and scans it for keys and tokens.

The zip is written OUTSIDE the repository. It holds the source, tests, scripts, docs, the newest report tables, the project files and
data_sample/. It never holds .env, .git, .venv, caches, egg-info build folders, the collected databases, any backup or the internal submission
checklist. A scan of every file of the zip (text and binary, including the sample database) looks for keys, tokens and the actual values of
SSI_API_KEY / SSI_API_SECRET of this machine; a hit stops the build, nothing is left behind and the report names the file and the rule only,
never the value.
"""
from __future__ import annotations

import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from liquidity_lens.envfile import parse_env

ZIP_STEM = "K244141644_LeTranKimThanh_SSIAPI_FinTech"
INCLUDE_DIRS = ("src", "tests", "scripts", "docs", ".streamlit", "data_sample")     # app/ lives in src/liquidity_lens/app
INCLUDE_FILES = ("README.md", "pyproject.toml", ".env.example", "all3.txt", "hose_all.txt", "hnx_all.txt", "upcom_all.txt",
                 "watchlist.txt", "watchlist_all.csv")                               # the lists are read by tests and scripts
SKIP_DIRS = frozenset({"__pycache__", "node_modules", ".git", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"})
SKIP_SUFFIXES = (".pyc", ".pyo", "-wal", "-shm", "-journal")
SKIP_FILES = frozenset({"docs/submission_checklist.md"})        # internal to-do list: stays in the repository only
SAMPLE_DIR = "data_sample"
MIN_KNOWN_VALUE_LEN = 8
ENV_NAMES = ("SSI_API_KEY", "SSI_API_SECRET")


class OutputInsideProject(Exception):
    """The zip must not be written inside the repository."""


@dataclass(frozen=True)
class Hit:
    member: str
    rule: str          # the name of the rule that matched, never the matched text


class SecretsFound(Exception):
    def __init__(self, hits: Sequence[Hit]) -> None:
        self.hits = list(hits)
        super().__init__("possible key or token in the zip: " + "; ".join(f"{h.member} ({h.rule})" for h in self.hits))


# ------------------------------------------------------------------------------------------------ what goes in
def _skipped(rel: Path) -> bool:
    parts = rel.parts
    name = rel.name
    if any(p in SKIP_DIRS or p.endswith(".egg-info") for p in parts):
        return True
    if name == ".env" or name.endswith(SKIP_SUFFIXES) or rel.as_posix() in SKIP_FILES:
        return True
    if "backup" in name.lower() or any("backup" in p.lower() for p in parts):
        return True
    if ".db" in name and not (parts[0] == SAMPLE_DIR and name.endswith(".db")):       # any other database, whatever its folder
        return True
    return False


def newest_tables_dir(root: Path) -> Path | None:
    dirs = sorted(p for p in (root / "reports").glob("tables*") if p.is_dir())
    return dirs[-1] if dirs else None


def collect_files(root: Path) -> list[str]:
    """Relative posix paths of what the zip holds, sorted."""
    root = Path(root)
    out: set[str] = set()
    bases = [root / d for d in INCLUDE_DIRS]
    newest = newest_tables_dir(root)
    if newest is not None:
        bases.append(newest)
    for base in bases:
        if not base.is_dir():
            continue
        for p in base.rglob("*"):
            if p.is_file() and not _skipped(p.relative_to(root)):
                out.add(p.relative_to(root).as_posix())
    for name in INCLUDE_FILES:
        if (root / name).is_file():
            out.add(name)
    return sorted(out)


def missing_expected(root: Path) -> list[str]:
    root = Path(root)
    miss = [n for n in INCLUDE_FILES if not (root / n).is_file()] + [d for d in INCLUDE_DIRS if not (root / d).is_dir()]
    if newest_tables_dir(root) is None:
        miss.append("reports/tables*")
    return miss


# ------------------------------------------------------------------------------------------------ the scan
_PLACEHOLDER = re.compile(rb"(?i)your|xxx|example|placeholder|dummy|fake|sample|changeme|<|\.\.\.")
_RULES: tuple[tuple[str, re.Pattern[bytes]], ...] = (
    ("key-or-secret-assignment", re.compile(
        rb"(?i)(?:api[_-]?key|api[_-]?secret|secret|token|password|passwd|authorization)[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9+/_\-.=]{16,})")),
    ("bearer-token", re.compile(rb"Bearer\s+([A-Za-z0-9._\-]{20,})")),
    ("jwt", re.compile(rb"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
)


def known_secret_values(root: Path | None = None, env_files: Iterable[Path] | None = None) -> list[str]:
    """Values of SSI_API_KEY / SSI_API_SECRET from the environment and from the .env files; values only live in memory."""
    values: list[str] = []
    for name in ENV_NAMES:
        v = os.environ.get(name, "")
        if v:
            values.append(v)
    files = env_files if env_files is not None else ([Path(root) / ".env"] if root is not None else [])
    for f in files:
        try:
            parsed = parse_env(Path(f).read_text(encoding="utf-8"))
        except OSError:
            continue
        values += [parsed[n] for n in ENV_NAMES if parsed.get(n)]
    return [v for v in dict.fromkeys(values) if len(v) >= MIN_KNOWN_VALUE_LEN]


def scan_bytes(data: bytes, known_values: Sequence[str] = ()) -> list[str]:
    """Names of the rules that match `data`."""
    rules: list[str] = []
    for name, pattern in _RULES:
        for m in pattern.finditer(data):
            value = m.group(1) if pattern.groups else m.group(0)
            if name != "jwt" and (not re.search(rb"\d", value) or _PLACEHOLDER.search(value)):
                continue                       # no digit (a word, an identifier) or an obvious placeholder: not a secret
            rules.append(name)
            break
    for v in known_values:
        if v.encode("utf-8") in data:
            rules.append("known-key-value")
            break
    return rules


def scan_zip(zip_path: Path, known_values: Sequence[str] = ()) -> list[Hit]:
    hits: list[Hit] = []
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            for rule in scan_bytes(zf.read(info), known_values):
                hits.append(Hit(info.filename, rule))
    return hits


# ------------------------------------------------------------------------------------------------ build
def build_zip(root: Path, out_dir: Path, check: bool = True, env_files: Iterable[Path] | None = None) -> Path:
    """Write <out_dir>/ZIP_STEM.zip from `root`. Raises OutputInsideProject, or SecretsFound (no zip is left) when `check` finds something."""
    root, out_dir = Path(root).resolve(), Path(out_dir).resolve()
    if out_dir == root or root in out_dir.parents:
        raise OutputInsideProject(f"{out_dir} is inside the project {root}")
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / f"{ZIP_STEM}.zip"
    tmp = out_dir / f"{ZIP_STEM}.zip.partial"
    files = collect_files(root)
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            for rel in files:
                zf.write(root / rel, f"{ZIP_STEM}/{rel}")
        if check:
            hits = scan_zip(tmp, known_secret_values(root, env_files))
            if hits:
                raise SecretsFound(hits)
        tmp.replace(final)
    finally:
        if tmp.exists():
            tmp.unlink()
    return final
