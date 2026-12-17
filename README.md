# ashare-pit (point-in-time A-share consensus + earnings surprise — open-source tool)

**English** | [中文](README.zh.md)

**In one sentence**: turn the Tushare `report_rc` broker-by-broker, report-dated earnings forecasts into **point-in-time (PIT) consensus as of any date**, and compute earnings surprises, bias correction, sigma and scoring metrics following the **Appendix C** definitions of the Samaya earnings-forecast evaluation. **No data is shipped** — code only; bring your own token.

> Samaya's evaluation protocol (2026-10-08) uses I/B/E/S-style US consensus. There is no open point-in-time consensus implementation for A-shares. This tool turns `report_rc` into a recomputable PIT series, maps each rule to Appendix C, and documents the A-share structural differences under "Limitations".

## Install

```bash
pip install -e .
# or run python -m ashare_pit ...
```

Dependencies: `pandas`, `requests` (does not depend on the tushare SDK).

Token lookup order: `--token-file` → env `TUSHARE_TOKEN` → `TUSHARE_TOKEN_FILE` → `~/.ashare_pit_token`.
**Never committed.**

## Usage

```bash
# 1) consensus visible on a prediction date (as of): latest report per broker, then median
ashare-pit consensus --code 600519.SH --asof 2026-04-10 --quarter 2025Q4

# 2) yearly surprise history: T-5-session consensus vs actual, plus express/forecast flag
ashare-pit history --code 600519.SH --years 2021-2025

# 3) Appendix-C metrics over a predictions file (optional baseline for paired cluster bootstrap)
ashare-pit score --pred examples/predictions.sample.jsonl
```

`--json` prints machine-readable output; `--cache-dir` sets the raw snapshot cache (default `~/.ashare_pit/cache`, one content-addressed JSON per request, never overwritten).

### Predictions file (JSONL)

```json
{"company": "600519.SH", "period": "2025Q4", "metric": "revenue", "pred": 17000000.0,
 "consensus": 18120300.0, "actual": 16883810.0, "sigma": 0.02, "kind": "ratio"}
```

- Amounts are in CNY 10k (same unit as `op_rt`/`np` in `report_rc`); `kind` defaults to `ratio` (relative surprise); `diff` is for margin / difference metrics.
- Scoring follows Appendix C: `error = mean(min(|pred−actual|/(scale·σ), 10))`, `scale = |actual|` (ratio) or 1 (diff); `hit` by sign relative to consensus; `surprise_correlation` is Spearman(ẑ, z) with `z = (y−r)/(kσ)`, `k=|r|` (ratio) or 1 (diff), both clipped at ±10.

## Caliber source and differences

- Source: Samaya AI research blog **Frontier AI models outperform human experts on earnings prediction** (2026-10-08), Appendix C.
- A-share adaptation (three measured differences, 2026-12-17):
  1. **Consensus is annual, not quarterly** (Wuliangye 2026H2: 26 annual rows vs 3 quarterly; CATL 75 vs 2) → the unit is the annual `2025Q4`;
  2. **Coverage is thin** (3-week window in Nov 2026: 1,407 stocks with any forecast; ≥8 brokers 37, ≥5 138, ≥3 412) → relax the coverage threshold to ≥3–5 brokers;
  3. **Pre-announcements leak the surprise** (FY2025 express reports: 1,149 firms ≈ 20%) → `history` checks `express`/`forecast` by default and sets a `pre_released` flag.
- `report_rc`'s `np` is the broker's net profit forecast; this tool compares it with `income.n_income_attr_p` (attributable to parent) — confirm the caliber yourself (see Limitations).

## Limitations (read before use)

- Only **annual** consensus is usable; quarterly consensus is far too thin for quarterly surprise scoring;
- `report_rc` coverage depends on the broker reports Tushare has captured — **not exhaustive**; `n_orgs` understates coverage;
- `report_rc` mixes **very old reports** (`report_date` up to 2–3 years back) and **rows in old reports whose `quarter` points to a future year with all values NaN**: therefore (a) all-NaN brokers are not counted in `n_orgs`, (b) the CLI defaults to `--max-age-days 365` and drops stale forecasts (pass `0` to disable);
- `income` may contain restatements: `ann_date_first` is used as the disclosure date, values come from the latest row (documented in fields); `income` is in **CNY**, converted to **CNY 10k** here to align with `report_rc`;
- There is no cross-sectional sigma-floor command: `apply_sigma_floor` is a helper and you pass the panel median sigma yourself;
- The token is governed by Tushare's terms: **do not redistribute raw data**; never commit the cache directory.

## Example output (measured 2026-12-17, `600519.SH`, `--years 2021-2025`)

```
      year    ann_date        asof        orgs    cons_rev     act_rev       s_rev     cons_np      act_np        s_np     pre_rel
  2021    20220331    20220324    56  10,902,500  10,619,015     -0.0260   5,204,900   5,246,014      0.0079     True
  ...
  2025    20260417    20260410    57  18,295,000  16,883,810     -0.0771   9,054,900   8,232,007     -0.0909    False
```

`pre_rel=True` comes from `forecast` (earnings pre-announcement, e.g. 2025-01-13) — the surprise in those years was already disclosed by the company; exclude them in an evaluation.

## Development and tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT (code only; no data in this repository).
