"""Point-in-time sell-side consensus built from Tushare ``report_rc``.

``report_rc`` carries one row per research report, with ``report_date`` and the
broker's forecasts (``op_rt`` 营业收入, ``np`` 净利润, ``eps``) for a target
``quarter`` (e.g. ``2026Q4`` means *fiscal year* 2026; A-share sell-side
forecasts are overwhelmingly annual — see README).
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from .calendar import norm_date
from .client import TushareClient

RC_FIELDS = "ts_code,report_date,org_name,quarter,op_rt,np,eps"


def quarter_from_period(period: str) -> str:
    """'20251231' -> '2025Q4' (period end date -> Tushare quarter label)."""
    p = str(period).replace("-", "")
    mapping = {"03": "Q1", "06": "Q2", "09": "Q3", "12": "Q4"}
    if p[4:6] not in mapping:
        raise ValueError(f"not a quarter end: {period}")
    return p[:4] + mapping[p[4:6]]


def normalize_quarter(q: str) -> str:
    """Accept '2026Q4', '2026q4', 'FY2026' or '20261231'."""
    s = str(q).strip().upper()
    if s.startswith("FY"):
        return s[2:] + "Q4"
    if len(s) == 8 and s.isdigit():
        return quarter_from_period(s)
    return s


def fetch_report_rc(client: TushareClient, ts_code: str, start: str, end: str) -> pd.DataFrame:
    """All report_rc rows for one ticker in [start, end], fetched year by year
    (one call per calendar year keeps row counts well below Tushare's caps)."""
    start, end = norm_date(start), norm_date(end)
    frames = []
    y0, y1 = int(start[:4]), int(end[:4])
    for y in range(y0, y1 + 1):
        a = max(start, f"{y}0101")
        b = min(end, f"{y}1231")
        df = client.query("report_rc", ts_code=ts_code, start_date=a, end_date=b,
                          fields=RC_FIELDS)
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame(columns=RC_FIELDS.split(","))
    out = pd.concat(frames, ignore_index=True).drop_duplicates()
    return out


def pit_consensus(rc: pd.DataFrame, asof: str, quarter: str,
                  max_age_days: int | None = None) -> dict:
    """Point-in-time consensus at close of ``asof`` for one fiscal period.

    Rules (mirroring Samaya Appendix C, adapted to annual A-share data):
      * only reports with ``report_date <= asof`` are visible;
      * optional ``max_age_days`` drops stale reports (a broker who stopped
        covering keeps an old forecast in ``report_rc`` forever);
      * per broker, keep the latest report (by report_date);
      * consensus value = cross-broker median of the per-broker latest.
    """
    asof = norm_date(asof)
    q = normalize_quarter(quarter)
    sub = rc[(rc["quarter"].astype(str).str.upper() == q)
             & (rc["report_date"].astype(str) <= asof)].copy()
    if max_age_days and not sub.empty:
        cutoff = (datetime.strptime(asof, "%Y%m%d")
                  - timedelta(days=int(max_age_days))).strftime("%Y%m%d")
        sub = sub[sub["report_date"].astype(str) >= cutoff]
    out = {"quarter": q, "asof": asof, "n_orgs": 0,
           "median": {"op_rt": None, "np": None, "eps": None},
           "iqr": {"op_rt": None, "np": None, "eps": None},
           "n": {"op_rt": 0, "np": 0, "eps": 0}}
    if sub.empty:
        return out
    sub = sub.sort_values("report_date")
    last = sub.groupby("org_name").tail(1)
    has_value = last[["op_rt", "np", "eps"]].notna().any(axis=1)
    out["n_orgs"] = int(has_value.sum())
    for col in ("op_rt", "np", "eps"):
        s = pd.to_numeric(last[col], errors="coerce").dropna()
        out["n"][col] = int(len(s))
        out["median"][col] = float(s.median()) if len(s) else None
        out["iqr"][col] = float(s.quantile(0.75) - s.quantile(0.25)) if len(s) >= 2 else None
    return out
