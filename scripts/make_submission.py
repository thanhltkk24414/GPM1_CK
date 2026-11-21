r"""Build the submission zip K244141644_LeTranKimThanh_NEOAPI_FinTech.zip OUTSIDE the repository and scan it for keys and tokens.

    python scripts/make_submission.py [--root .] [--out D:\GPM1_CK_backup\submission]

Included: src (with the app), tests, scripts, docs (with ui-prototype and ui-screenshots), .streamlit, the newest reports/tables*, README.md,
pyproject.toml, .env.example, the symbol lists, data_sample/. Never included: .env, .git, .venv, caches, any other database, any backup.
The scan covers every file of the zip; on a hit the build stops, no zip is left and only the file and the rule are printed. Nothing is
sent anywhere: this only writes the zip.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

from liquidity_lens import submission as sub

DEFAULT_OUT = Path(r"D:\GPM1_CK_backup\submission")


def _size(n: int) -> str:
    return f"{n / 1024 / 1024:.2f} MB" if n >= 1024 * 1024 else f"{n / 1024:.1f} KB"


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]), help="project folder (default: this repository)")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="folder for the zip, must be outside the project")
    args = ap.parse_args(argv)
    root = Path(args.root)
    missing = sub.missing_expected(root)
    if missing:
        print("Không có (bỏ qua): " + ", ".join(missing))
    try:
        zp = sub.build_zip(root, Path(args.out))
    except sub.OutputInsideProject as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except sub.SecretsFound as exc:
        print("DỪNG: quét khóa thấy chuỗi giống khóa hoặc token trong gói nộp; không tạo file zip.", file=sys.stderr)
        for h in exc.hits:
            print(f"  {h.member}  [{h.rule}]", file=sys.stderr)
        return 3
    with zipfile.ZipFile(zp) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
    print(f"{len(infos)} file trong {zp.name}:")
    for i in infos:
        print(f"  {i.filename.split('/', 1)[1]}  {_size(i.file_size)}")
    print(f"Quét khóa: {len(infos)} file đã quét, không thấy khóa hay token.")
    print(f"{zp}  {_size(zp.stat().st_size)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
