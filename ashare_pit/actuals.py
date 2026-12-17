"""Reported annual actuals and pre-release disclosures (express / forecast)."""
from __future__ import annotations

import pandas as pd

from .calendar import norm_date
from .client import TushareClient

INCOME_FIELDS = ("ts_code,ann_date,f_ann_date,end_date,report_type,revenue,"
                 "total_revenue,n_income_attr_p,n_income,basic_eps")


def fetch_annual_actual(client: TushareClient, ts_code: str, year: int) -> dict | None:
    """Reported FY actuals for ``year`` (period = YYYY1231) from ``income``.

    ``ann_date_first`` is the earliest announcement date seen for that period
    (the disclosure date a PIT study needs for T-5); values come from the
    latest row (restatements included). Report type 1 (合并报表) is preferred.
    """
    df = client.query("income", ts_code=ts_code, period=f"{year}1231", fields=INCOME_FIELDS)
    if df.empty:
        return None
    rt = df[df["report_type"].astype(str) == "1"]
    if rt.empty:
        rt = df
    rt = rt.sort_values("ann_date")
    first = str(int(rt["ann_date"].min()))
    last = rt.iloc[-1]
    rev = last.get("revenue")
    if pd.isna(rev) or rev == 0:
        rev = last.get("total_revenue")
    # income reports in 元; report_rc (op_rt / np) is in 万元 — align to 万元 here.
    wan = 1e4
    return {
        "year": year,
        "ann_date_first": first,
        "ann_date_last": str(int(last["ann_date"])),
        "units": "万元",
        "revenue": None if pd.isna(rev) else float(rev) / wan,
        "n_income_attr_p": (None if pd.isna(last.get("n_income_attr_p"))
                            else float(last["n_income_attr_p"]) / wan),
        "n_income": None if pd.isna(last.get("n_income")) else float(last["n_income"]) / wan,
        "basic_eps": None if pd.isna(last.get("basic_eps")) else float(last["basic_eps"]),
    }


def pre_release_flags(client: TushareClient, ts_code: str, year: int, asof: str) -> dict:
    """Was the FY result already pre-announced (express / forecast) by ``asof``?

    A-share firms can disclose 业绩快报 (express) or 业绩预告 (forecast) before
    the annual report; such instances must be excluded or flagged — otherwise
    the task collapses into reading the company's own pre-announcement.
    """
    asof = norm_date(asof)
    period = f"{year}1231"
    flags: dict = {"express": [], "forecast": []}
    try:
        ex = client.query("express", ts_code=ts_code, fields="ts_code,ann_date,end_date")
    except Exception:
        ex = pd.DataFrame()
    for _, row in ex.iterrows():
        if str(int(row["end_date"])) == period and str(int(row["ann_date"])) <= asof:
            flags["express"].append(str(int(row["ann_date"])))
    try:
        fc = client.query("forecast", ts_code=ts_code, fields="ts_code,ann_date,end_date,type")
    except Exception:
        fc = pd.DataFrame()
    for _, row in fc.iterrows():
        if str(int(row["end_date"])) == period and str(int(row["ann_date"])) <= asof:
            flags["forecast"].append(str(int(row["ann_date"])))
    flags["pre_released"] = bool(flags["express"] or flags["forecast"])
    return flags
