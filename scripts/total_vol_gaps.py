"""Find and measure the gaps of the exchange's running volume total (`trade_tick.total_vol`), per day, board and symbol. Read-only on the database.

    python scripts/total_vol_gaps.py --db data/liquidity_lens.db --dates 2026-11-18,2026-11-19,2026-11-20,2026-11-23,2026-11-25 [--out docs/validation] [--report reports/total_vol_gaps.md]

For each day it prints: the market-wide silences inside trading time, the gaps by board (number, symbols, shares, estimated value), the gaps by the time of the tick that
exposes them, the biggest symbols, the check of each reconciled symbol against securitiesSummary (difference ws - REST, the shares of its gaps, the residual) and, for
2026-11-20, the comparison with the earlier estimate (-26.69% of the shares, -27.89% of the value of 15 symbols). With --out it also writes two CSV files
(total_vol_gaps_by_board.csv and total_vol_gaps_reconcile.csv, UTF-8 with BOM); with --report a Markdown report. Without them nothing is written. The database is opened
read-only and is never written. The logic is in liquidity_lens.analytics.total_vol_gaps (what total_vol is and its limits are in that module's docstring).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics import total_vol_gaps as tg  # noqa: E402


def _n(x) -> str:
    return f"{int(x):,}".replace(",", ".")


def _pct(x: float) -> str:
    return f"{x * 100:+.2f}%".replace(".", ",")


def build(conn, days: list[str]) -> tuple[list[str], pd.DataFrame, pd.DataFrame]:
    """(report lines, by-board table of all days, reconcile table of all days)."""
    lines: list[str] = []
    boards, recs = [], []
    for day in days:
        gaps = tg.find_gaps(conn, day)
        by_board = tg.summarize_by_board(gaps, day)
        rec = tg.reconcile_vs_gaps(conn, day)
        boards.append(by_board)
        if not rec.empty:
            recs.append(rec.assign(day=day))
        n_all = int(conn.execute("SELECT COUNT(*) FROM trade_tick WHERE ts >= ? AND ts < ?", (day, day + "~")).fetchone()[0])
        lines.append(f"## {day}")
        lines.append(f"- Tick: {_n(n_all)}; tick không có total_vol (bỏ qua): {_n(tg.null_total_vol_ticks(conn, day))}; tick có total_vol lùi so với tick trước (bất thường): {_n(len(tg.anomalies(conn, day)))}.")
        sil = tg.market_silences(conn, day, 60)
        if sil.empty:
            lines.append("- Không có khoảng im lặng của cả thị trường (>= 60 giây) trong giờ giao dịch.")
        else:
            for r in sil.itertuples():
                lines.append(f"- Im lặng của cả thị trường trong giờ giao dịch: {r.start[11:]} đến {r.end[11:]} ({_n(r.seconds)} giây).")
        lines.append(f"- Khoảng hụt total_vol: {_n(len(gaps))} lần ở {_n(gaps['symbol'].nunique() if len(gaps) else 0)} mã, {_n(gaps['gap_shares'].sum() if len(gaps) else 0)} cổ phiếu "
                     f"(giá trị ước tính {_n(gaps['est_value'].sum() if len(gaps) else 0)} đồng, [Giả định] khối lượng hụt nhân giá của tick lộ ra khoảng hụt).")
        lines.append("")
        lines.append("| Sàn | Số lần | Số mã | Cổ phiếu hụt | Giá trị ước tính (đồng) |")
        lines.append("|---|---|---|---|---|")
        for r in by_board.itertuples():
            lines.append(f"| {r.board} | {_n(r.n_gaps)} | {_n(r.n_symbols)} | {_n(r.gap_shares)} | {_n(r.est_value)} |")
        lines.append("")
        if len(gaps):
            hour = gaps.assign(h=gaps["to_ts"].str[11:13] + ":" + gaps["to_ts"].str[14:16].astype(int).floordiv(15).mul(15).astype(str).str.zfill(2))
            by_time = hour.groupby("h")["gap_shares"].agg(["count", "sum"])
            lines.append("Khoảng hụt theo thời điểm tick lộ ra (mỗi 15 phút): " + "; ".join(f"{h} {_n(r['count'])} lần, {_n(r['sum'])} cp" for h, r in by_time.iterrows()) + ".")
            top = gaps.groupby(["symbol", "board"])["gap_shares"].sum().sort_values(ascending=False).head(8)
            lines.append("Mã hụt nhiều nhất: " + "; ".join(f"{s} ({b}) {_n(v)}" for (s, b), v in top.items()) + ".")
            lines.append("")
        if not rec.empty:
            tot = tg.compare_with_estimate(rec)
            ok = int(rec["explained"].sum())
            lines.append(f"Đối chiếu với securitiesSummary ({len(rec)} mã): chênh websocket - REST = {_n(tot['diff'])} cp ({_pct(tot['diff_share_of_rest'])} của REST); khoảng hụt total_vol = {_n(tot['gap_shares'])} cp; "
                         f"{ok}/{len(rec)} mã có phần dư (chênh + hụt) bằng 0.")
            lines.append("")
            lines.append("| Mã | Sàn | KL websocket | totalMatch (REST) | Chênh | Khoảng hụt total_vol | Phần dư | Giải thích hết |")
            lines.append("|---|---|---|---|---|---|---|---|")
            for r in rec.itertuples():
                lines.append(f"| {r.symbol} | {r.board} | {_n(r.ws_qty)} | {_n(r.rest_total_match)} | {_n(r.diff)} | {_n(r.gap_shares)} | {_n(r.residual)} | {'có' if r.explained else 'không'} |")
            lines.append("")
            idx = tg.index_vs_gaps(conn, day)
            if not idx.empty:
                lines.append("Chỉ số (chỉ ghi lại; phần dư là chênh của tập chứng khoán chỉ số so với tập mã collector theo dõi (chưa xác minh)):")
                lines.append("")
                lines.append("| Sàn | Chỉ số | KL websocket của sàn | totalMatch (REST) | Chênh | Khoảng hụt total_vol của sàn | Phần dư |")
                lines.append("|---|---|---|---|---|---|---|")
                for r in idx.itertuples():
                    lines.append(f"| {r.board} | {r.index} | {_n(r.ws_qty)} | {_n(r.rest_total_match)} | {_n(r.diff)} | {_n(r.gap_shares)} | {_n(r.residual)} |")
                lines.append("")
            if day == "2026-11-20":
                old = tg.OLD_ESTIMATE_20_11
                lines.append(f"So với ước lượng cũ của 20/11 (docs/design.md mục 12): websocket thiếu {_n(old['missing_shares'])} cp trên {_n(old['total_shares'])} ({old['share_pct']:+.2f}%) và "
                             f"{_n(old['missing_value'])} đồng trên {_n(old['total_value'])} ({old['value_pct']:+.2f}%) cho 15 mã. Đo mới: chênh {_n(-tot['diff'])} cp thiếu trên {_n(tot['rest_total'])} "
                             f"({_pct(tot['diff_share_of_rest'])}), khoảng hụt total_vol {_n(tot['gap_shares'])} cp ({_pct(-tot['gap_share_of_rest'])} của REST). "
                             f"Giá trị ước tính của khoảng hụt của 15 mã: {_n(tg.estimated_value(gaps, rec['symbol']))} đồng (ước tính [Giả định], khối lượng hụt nhân giá của tick lộ ra) so với "
                             f"{_n(old['missing_value'])} đồng của ước lượng cũ (chênh giá trị REST - websocket).")
                lines.append("")
    by_board_all = pd.concat(boards, ignore_index=True) if boards else pd.DataFrame()
    rec_all = pd.concat(recs, ignore_index=True) if recs else pd.DataFrame()
    return lines, by_board_all, rec_all


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(config.DB_PATH), help="SQLite path (opened read-only)")
    ap.add_argument("--dates", required=True, help="comma-separated trading dates YYYY-MM-DD")
    ap.add_argument("--out", help="directory for total_vol_gaps_by_board.csv and total_vol_gaps_reconcile.csv (UTF-8 with BOM)")
    ap.add_argument("--report", help="Markdown report file")
    args = ap.parse_args(argv)
    days = [d.strip() for d in args.dates.split(",") if d.strip()]
    try:
        conn = tg.connect_ro(args.db)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    try:
        lines, by_board, rec = build(conn, days)
    finally:
        conn.close()
    head = ["# Khoảng hụt total_vol (khối lượng lũy kế do sàn gửi)", "",
            "total_vol là khối lượng khớp lũy kế trong ngày của mã do sàn gửi kèm mỗi tick (docs/ssi/05: \"Tổng khối lượng khớp trong ngày\"). Khoảng hụt = total_vol của tick sau trừ total_vol của tick "
            "trước trừ qty của tick sau: phần khối lượng sàn đã đếm mà không có tick nào của collector. Chỉ cho biết khoảng hụt nằm giữa tick trước và tick lộ ra nó. "
            "Không điền, không nội suy. Cơ sở dữ liệu chỉ đọc.", ""]
    text = "\n".join(head + lines)
    print(text)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        by_board.to_csv(out / "total_vol_gaps_by_board.csv", index=False, encoding="utf-8-sig")
        rec.to_csv(out / "total_vol_gaps_reconcile.csv", index=False, encoding="utf-8-sig")
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
