"""Command line interface for ashare-pit."""
from __future__ import annotations

import argparse
import json
import statistics
import sys

from .actuals import fetch_annual_actual, pre_release_flags
from .calendar import norm_date, shift_back
from .client import TushareClient, TushareError
from .consensus import fetch_report_rc, normalize_quarter, pit_consensus
from .metrics import capped_error, cluster_bootstrap_p, score_records
from .surprise import annual_surprises, summarize_history


def _client(args) -> TushareClient:
    return TushareClient(token_file=getattr(args, "token_file", None),
                         cache_dir=getattr(args, "cache_dir", None),
                         use_cache=not getattr(args, "no_cache", False))


def _parse_years(spec: str) -> list[int]:
    """'2021-2025' or '2021,2023,2024' -> list[int]."""
    if "-" in spec:
        a, b = spec.split("-", 1)
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in spec.split(",")]


def cmd_consensus(args) -> int:
    client = _client(args)
    rc = fetch_report_rc(client, args.code, f"{int(args.asof[:4]) - 2}0101", norm_date(args.asof))
    cons = pit_consensus(rc, args.asof, args.quarter, max_age_days=args.max_age_days)
    if args.json:
        print(json.dumps(cons, ensure_ascii=False, indent=2))
        return 0
    print(f"{args.code} {cons['quarter']} consensus as of {cons['asof']} "
          f"({cons['n_orgs']} brokers, latest report per broker)")
    for col, label in (("op_rt", "revenue (万元)"), ("np", "net profit (万元)"), ("eps", "EPS (元)")):
        med = cons["median"].get(col)
        if med is None:
            print(f"  {label:<20} n/a")
        else:
            print(f"  {label:<20} median={med:,.2f}  n={cons['n'][col]}  IQR={cons['iqr'][col]}")
    return 0


def cmd_history(args) -> int:
    client = _client(args)
    years = _parse_years(args.years)
    rows = annual_surprises(client, args.code, years, shift_days=args.shift,
                            use_exclusions=not args.no_exclusions,
                            max_age_days=args.max_age_days)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0
    print(f"{args.code}  annual surprises (consensus at T-{args.shift} sessions before the annual report)")
    hdr = ("year", "ann_date", "asof", "orgs", "cons_rev", "act_rev",
           "s_rev", "cons_np", "act_np", "s_np", "pre_rel")
    print("  ".join(f"{h:>10}" for h in hdr))
    for r in rows:
        if r.get("status") != "ok":
            print(f"{r['year']:>6}  {r.get('status')}")
            continue
        def f(v, nd=4):
            return "n/a" if v is None else (f"{v:.{nd}f}" if abs(v) < 1000 else f"{v:,.0f}")
        print(f"{r['year']:>6}  {r['ann_date']:>10}  {r['asof']:>10}  {r['n_orgs']:>4}  "
              f"{f(r['consensus_revenue']):>10}  {f(r['actual_revenue']):>10}  "
              f"{f(r['surprise_revenue']):>10}  {f(r['consensus_np']):>10}  "
              f"{f(r['actual_np']):>10}  {f(r['surprise_np']):>10}  "
              f"{str(r.get('pre_released', '')):>7}")
    ok = [r for r in rows if r.get("status") == "ok"]
    if ok:
        sr = summarize_history(ok, "surprise_revenue", args.n)
        sn = summarize_history(ok, "surprise_np", args.n)
        print()
        print(f"last {args.n}: revenue median={sr['median']} sigma={sr['sigma']} "
              f"bias_factor={sr['bias_factor']}")
        print(f"last {args.n}: net profit median={sn['median']} sigma={sn['sigma']} "
              f"bias_factor={sn['bias_factor']}")
    return 0


def _load_jsonl(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def _err_of(rec: dict) -> float | None:
    kind = rec.get("kind", "ratio")
    scale = rec.get("scale")
    if scale is None:
        scale = abs(rec["actual"]) if kind == "ratio" else 1.0
    if not scale:
        return None
    return capped_error(rec["pred"], rec["actual"], rec["sigma"], scale)


def cmd_score(args) -> int:
    records = _load_jsonl(args.pred)
    out = score_records(records)
    if args.baseline:
        base = _load_jsonl(args.baseline)
        key = lambda r: (r.get("company"), r.get("period"), r.get("metric"))
        bmap = {key(r): r for r in base}
        per_company: dict = {}
        for r in records:
            b = bmap.get(key(r))
            if b is None:
                continue
            e_model, e_base = _err_of(r), _err_of(b)
            if e_model is None or e_base is None:
                continue
            per_company.setdefault(r.get("company"), []).append(e_base - e_model)
        diffs = [statistics.fmean(v) for v in per_company.values()]
        out["vs_baseline"] = cluster_bootstrap_p(diffs, n_boot=args.boot, seed=args.seed)
        out["vs_baseline"]["convention"] = "positive = model better (baseline error - model error)"
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for k, v in out.items():
            print(f"{k}: {json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ashare-pit",
        description="Point-in-time A-share consensus, earnings surprises and Appendix-C scoring.",
    )
    p.add_argument("--token-file", help="file holding the Tushare token")
    p.add_argument("--cache-dir", help="raw snapshot cache (default ~/.ashare_pit/cache)")
    p.add_argument("--no-cache", action="store_true", help="bypass the raw snapshot cache")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("consensus", help="PIT consensus for one ticker and period")
    c.add_argument("--code", required=True, help="ts_code, e.g. 600519.SH")
    c.add_argument("--asof", required=True, help="prediction date, YYYY-MM-DD or YYYYMMDD")
    c.add_argument("--quarter", required=True, help="2025Q4 / FY2025 / 20251231")
    c.add_argument("--max-age-days", type=int, default=365,
                   help="drop broker reports older than this (default 365; 0 = keep all)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(func=cmd_consensus)

    h = sub.add_parser("history", help="annual surprise history + bias/sigma summary")
    h.add_argument("--code", required=True)
    h.add_argument("--years", required=True, help="e.g. 2021-2025 or 2021,2023,2024")
    h.add_argument("--shift", type=int, default=5, help="trading sessions before the report (default 5)")
    h.add_argument("--n", type=int, default=8, help="how many past surprises to summarise")
    h.add_argument("--no-exclusions", action="store_true", help="skip express/forecast checks")
    h.add_argument("--max-age-days", type=int, default=365,
                   help="drop broker reports older than this (default 365; 0 = keep all)")
    h.add_argument("--json", action="store_true")
    h.set_defaults(func=cmd_history)

    s = sub.add_parser("score", help="Appendix-C metrics over a predictions JSONL")
    s.add_argument("--pred", required=True, help="predictions JSONL (one record per line)")
    s.add_argument("--baseline", help="optional baseline JSONL for a paired bootstrap vs the model")
    s.add_argument("--boot", type=int, default=2000)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_score)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except TushareError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
