"""SSE trading-calendar helpers (via Tushare ``trade_cal``)."""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from .client import TushareClient


def norm_date(d: str) -> str:
    """Accept '2026-04-10' or '20260410' -> '20260410'."""
    d = str(d).strip().replace("-", "").replace("/", "")
    if len(d) != 8 or not d.isdigit():
        raise ValueError(f"bad date: {d!r} (expected YYYYMMDD or YYYY-MM-DD)")
    return d


def trade_days(client: TushareClient, start: str, end: str) -> list[str]:
    """Open SSE trading days in [start, end], ascending."""
    df = client.query("trade_cal", exchange="SSE", start_date=norm_date(start),
                      end_date=norm_date(end), fields="cal_date,is_open")
    if df.empty:
        return []
    opened = df[pd.to_numeric(df["is_open"], errors="coerce").fillna(0).astype(int) == 1]
    return sorted(str(int(x)) for x in opened["cal_date"])


def shift_back(client: TushareClient, day: str, n: int = 5) -> str:
    """The trading day ``n`` sessions *before* ``day`` (strictly earlier).

    If ``day`` is not a trading day, the last trading day before it is used
    as the anchor, mirroring "T-n trading sessions before the release".
    """
    day = norm_date(day)
    start = (datetime.strptime(day, "%Y%m%d") - timedelta(days=45 + 2 * n)).strftime("%Y%m%d")
    days = [d for d in trade_days(client, start, day) if d < day]
    if len(days) <= n - 1:
        raise ValueError(f"not enough trading days before {day}")
    return days[-n]
