"""Per-fiscal-year surprises and the bias-corrected baseline / sigma (Appendix C)."""
from __future__ import annotations

import math
import statistics

from .actuals import fetch_annual_actual, pre_release_flags
from .calendar import shift_back
from .consensus import fetch_report_rc, pit_consensus
from .client import TushareClient


def annual_surprises(client: TushareClient, ts_code: str, years: list[int],
                     shift_days: int = 5, use_exclusions: bool = True,
                     max_age_days: int | None = None) -> list[dict]:
    """For each fiscal year: PIT consensus at T-5 sessions before the annual
    report, the reported actual, and the relative surprise for revenue and
    net profit attributable to parent.

    The ``report_rc`` window is fetched once and filtered locally by as-of date.
    """
    years = sorted(int(y) for y in years)
    rc = fetch_report_rc(client, ts_code, f"{years[0] - 1}0101", f"{years[-1] + 1}0630")
    rows: list[dict] = []
    for y in years:
        act = fetch_annual_actual(client, ts_code, y)
        if act is None:
            rows.append({"year": y, "status": "no_income"})
            continue
        asof = shift_back(client, act["ann_date_first"], shift_days)
        cons = pit_consensus(rc, asof, f"{y}Q4", max_age_days=max_age_days)
        c_rev = cons["median"].get("op_rt")
        c_np = cons["median"].get("np")
        row = {
            "year": y,
            "status": "ok",
            "ann_date": act["ann_date_first"],
            "asof": asof,
            "n_orgs": cons["n_orgs"],
            "consensus_revenue": c_rev,
            "consensus_np": c_np,
            "actual_revenue": act["revenue"],
            "actual_np": act["n_income_attr_p"],
            "actual_eps": act["basic_eps"],
            "surprise_revenue": ((act["revenue"] - c_rev) / c_rev
                                 if (c_rev and act["revenue"] is not None) else None),
            "surprise_np": ((act["n_income_attr_p"] - c_np) / c_np
                            if (c_np and act["n_income_attr_p"] is not None) else None),
        }
        if use_exclusions:
            flags = pre_release_flags(client, ts_code, y, asof)
            row["pre_released"] = flags["pre_released"]
            row["express_dates"] = flags["express"]
            row["forecast_dates"] = flags["forecast"]
        rows.append(row)
    return rows


def summarize_history(rows: list[dict], metric: str = "surprise_revenue", n: int = 8) -> dict:
    """Median / std of the last ``n`` valid surprises + the bias factor.

    bias factor = max(0, median) — the "only lift, never lower" rule of
    Appendix C (revenue/net profit are ratio metrics here).
    """
    vals = [r[metric] for r in rows
            if r.get("status") == "ok" and isinstance(r.get(metric), (int, float))
            and not math.isnan(r[metric])]
    vals = vals[-n:]
    if not vals:
        return {"n": 0, "median": None, "sigma": None, "bias_factor": None}
    med = statistics.median(vals)
    sigma = statistics.stdev(vals) if len(vals) > 1 else None
    return {"n": len(vals), "median": med, "sigma": sigma, "bias_factor": max(0.0, med)}


def apply_sigma_floor(sigma: float | None, panel_sigmas: list[float]) -> float | None:
    """sigma_i = max(sigma_i, 0.25 * median_j(sigma_j)) — Appendix C floor."""
    if sigma is None:
        return None
    valid = [s for s in panel_sigmas if s is not None and not math.isnan(s)]
    if not valid:
        return sigma
    return max(sigma, 0.25 * statistics.median(valid))
