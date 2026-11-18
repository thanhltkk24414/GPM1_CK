"""SAMPLE DATA, NOT MARKET DATA.

Responses shaped like GET /api/v3/data/securitiesSummary: the 25 field names of docs/ssi/06-data-securities-summary.md,
every value a string, `tradingDate` as YYYY/MM/DD, plus the `code` / `msg` members and rate-limit headers observed on
2026-11-16. Every NUMBER below is invented. Symbols AAA/HHH/UUU/... are invented too. Used only to test parsing,
rate-limit handling and the comparison logic; no call is made to SSI.
"""
from __future__ import annotations

import json

FIELDS = (
    "symbol", "tradingDate", "priceChange", "priceChangePercentage", "open", "high", "low", "close", "average",
    "totalMatch", "totalMatchValue", "totalBuy", "totalTradeBuy", "totalSell", "totalTradeSell", "totalForeignBuy",
    "totalForeignBuyValue", "totalForeignSell", "totalForeignSellValue", "remainForeignRoom", "totalForeignRoom",
    "totalDeal", "totalDealValue", "openInterest", "settlementPrice",
)


def record(symbol: str, date: str, total_match: int, total_value: int, deal: int = 0, close: int = 20000) -> dict:
    """One `data[]` item (SAMPLE). `date` is YYYY/MM/DD."""
    rec = {f: "0" for f in FIELDS}
    rec.update({
        "symbol": symbol, "tradingDate": date, "open": str(close), "high": str(close), "low": str(close),
        "close": str(close), "average": str(close), "totalMatch": str(total_match), "totalMatchValue": str(total_value),
        "totalDeal": str(deal), "totalDealValue": str(deal * close), "openInterest": None, "settlementPrice": None,
    })
    return rec


def response(records: list[dict], remaining: int = 19, limit: int = 20, status: int = 200, page_size: int = 10,
             pages: int = 1, items: int | None = None) -> tuple[int, dict, str]:
    """(status, headers, body text) as the http function would return it (SAMPLE)."""
    body = {"code": 200, "msg": "", "data": records, "pageSize": page_size, "pageIndex": 1, "pagesCount": pages,
            "itemsCount": len(records) if items is None else items}
    return status, {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(remaining)}, json.dumps(body)


def error_response(code: str = "400xxx", msg: str = "Invalid parameter", status: int = 400, remaining: int = 18):
    return status, {"X-RateLimit-Limit": "20", "X-RateLimit-Remaining": str(remaining)}, json.dumps({"code": code, "msg": msg})


# SAMPLE session of 2026-11-18 on invented symbols: (symbol, board, qty matched in the websocket stream, price, REST totalMatch)
DAY = "2026/11/18"
SYMBOLS = [
    ("AAA", "HOSE", 1_000_000, 20_000, 1_000_000),     # exact match
    ("BBB", "HOSE", 500_000, 10_000, 520_000),         # websocket total lower by 20,000 (3.85%)
    ("CCC", "HNX", 200_000, 15_000, 200_000),
    ("DDD", "UPCOM", 90_000, 5_000, 99_000),
    ("EEE", "HOSE", 50_000, 30_000, 50_000),
]
