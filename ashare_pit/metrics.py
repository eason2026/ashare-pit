"""Appendix-C scoring: capped error, hit rate, surprise correlation, bootstrap.

Pure functions, no third-party dependencies (same arithmetic everywhere, so a
reader can re-run a number by hand — see Samaya's Appendix C for the originals).
"""
from __future__ import annotations

import math
import random
import statistics


def capped_error(pred: float, actual: float, sigma: float, scale: float = 1.0,
                 cap: float = 10.0) -> float:
    """min(|pred - actual| / (scale * sigma), cap)."""
    if sigma is None or sigma <= 0:
        raise ValueError("sigma must be positive")
    return min(abs(pred - actual) / (scale * sigma), cap)


def hit(pred: float, actual: float, consensus: float) -> bool | None:
    """Did prediction and actual land on the same side of consensus? None on ties."""
    dp, da = pred - consensus, actual - consensus
    if dp == 0 or da == 0:
        return None
    return (dp > 0) == (da > 0)


def bias_corrected(consensus: float, past_surprises: list[float], kind: str = "ratio") -> float:
    """Lift-only bias correction: c = r*(1+max(0,median s)) or r+max(0,median s)."""
    vals = [v for v in past_surprises if v is not None and not math.isnan(v)]
    b = max(0.0, statistics.median(vals)) if vals else 0.0
    return consensus * (1.0 + b) if kind == "ratio" else consensus + b


def _average_ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        r = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    return ranks


def spearman(x: list[float], y: list[float]) -> float | None:
    """Spearman rank correlation with average ranks for ties; None if degenerate."""
    if len(x) != len(y) or len(x) < 3:
        return None
    rx, ry = _average_ranks(list(x)), _average_ranks(list(y))
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return None if den == 0 else num / den


def surprise_z(pred: float, actual: float, consensus: float, sigma: float,
               kind: str = "ratio", clip: float = 10.0) -> tuple[float, float]:
    """Standardised predicted / actual surprise (both clipped at ±clip)."""
    k = abs(consensus) if kind == "ratio" else 1.0
    zp = (pred - consensus) / (k * sigma)
    za = (actual - consensus) / (k * sigma)
    return max(-clip, min(clip, zp)), max(-clip, min(clip, za))


def cluster_bootstrap_p(diffs_by_company: list[float], n_boot: int = 2000,
                        seed: int = 0) -> dict:
    """One-sided paired company-cluster bootstrap.

    ``diffs_by_company``: per-company mean of (baseline error − model error).
    Positive values mean the model is better. Returns the share of bootstrap
    resamples whose mean is <= 0 — a small p means "consistently better".
    """
    if not diffs_by_company:
        return {"n_company": 0, "mean": None, "p_one_sided": None}
    rng = random.Random(seed)
    n = len(diffs_by_company)
    count_le0 = 0
    means = []
    for _ in range(n_boot):
        sample = [diffs_by_company[rng.randrange(n)] for _ in range(n)]
        m = sum(sample) / n
        means.append(m)
        if m <= 0:
            count_le0 += 1
    return {
        "n_company": n,
        "mean": sum(diffs_by_company) / n,
        "p_one_sided": (count_le0 + 1) / (n_boot + 1),
        "boot_sd": statistics.pstdev(means) if n_boot > 1 else None,
    }


def score_records(records: list[dict]) -> dict:
    """Aggregate predictions against actuals using the Appendix-C metrics.

    Each record needs: company, metric, pred, actual, consensus, sigma,
    and optional kind ('ratio' default | 'diff') and scale.
    """
    errors, hits, zp, za = [], [], [], []
    for r in records:
        kind = r.get("kind", "ratio")
        scale = r.get("scale")
        if scale is None:
            scale = abs(r["actual"]) if kind == "ratio" else 1.0
        if not scale:
            continue
        errors.append(capped_error(r["pred"], r["actual"], r["sigma"], scale))
        h = hit(r["pred"], r["actual"], r["consensus"])
        if h is not None:
            hits.append(1.0 if h else 0.0)
        p, a = surprise_z(r["pred"], r["actual"], r["consensus"], r["sigma"], kind)
        zp.append(p)
        za.append(a)
    return {
        "n_records": len(records),
        "prediction_error": statistics.fmean(errors) if errors else None,
        "hit_rate": statistics.fmean(hits) if hits else None,
        "n_hits_scored": len(hits),
        "surprise_correlation": spearman(zp, za),
    }
