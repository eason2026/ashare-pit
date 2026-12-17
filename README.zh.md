# ashare-pit（A 股版点对点一致预期 + 财报惊喜，开源工具）

[English](README.md) | **中文**

**一句话**：把 Tushare `report_rc` 里**逐家券商、带报告日期**的盈利预测，做成**截至某日（PIT）的一致预期**，并照 Samaya 财报预测评测**附录 C** 的口径算财报 surprise、偏差修正、σ 与打分指标。**不含任何数据**，只发代码；token 自备。

> Samaya 的评测协议（2026-10-08）用美股 I/B/E/S 类一致预期；A 股没有开放的点对点一致预期实现。本工具把 `report_rc` 做成可复算的 PIT 序列，口径逐条对应附录 C，A 股的结构差异写进「限制」。

## 安装

```bash
pip install -e .
# 或直接 python -m ashare_pit ...
```

依赖：`pandas`、`requests`（不依赖 tushare SDK）。

Token 解析顺序：`--token-file` → 环境变量 `TUSHARE_TOKEN` → `TUSHARE_TOKEN_FILE` → `~/.ashare_pit_token`。
**不写入仓库**。

## 用法

```bash
# 1) 某只票在某个预测日（as of）看到的一致预期（按机构取最新，再取中位）
ashare-pit consensus --code 600519.SH --asof 2026-04-10 --quarter 2025Q4

# 2) 逐年 surprise 历史：T-5 交易日的 consensus vs 实际，以及是否已发预告/快报
ashare-pit history --code 600519.SH --years 2021-2025

# 3) 对一组预测算附录 C 指标（可带 baseline 做配对 cluster bootstrap）
ashare-pit score --pred examples/predictions.sample.jsonl
```

`--json` 输出机器可读结果；`--cache-dir` 指定原始快照缓存（默认 `~/.ashare_pit/cache`，每个请求一个内容寻址 JSON，不覆盖）。

### 预测文件格式（JSONL）

```json
{"company": "600519.SH", "period": "2025Q4", "metric": "revenue", "pred": 17000000.0,
 "consensus": 18120300.0, "actual": 16883810.0, "sigma": 0.02, "kind": "ratio"}
```

- 金额单位：万元（与 `report_rc` 的 `op_rt`/`np` 一致）；`kind` 默认 `ratio`（相对 surprise）；`diff` 用于毛利率/差值类。
- 打分照附录 C：`error = mean(min(|pred−actual|/(scale·σ), 10))`，`scale = |actual|`（ratio）或 1（diff）；`hit` 按相对 consensus 的符号；`surprise_correlation` 为 Spearman(ẑ, z)，`z = (y−r)/(kσ)`、`k=|r|`（ratio）或 1（diff），两端 clip ±10。

## 口径来源与差异

- 源：Samaya AI 研究博客 **Frontier AI models outperform human experts on earnings prediction**（2026-10-08）Appendix C。
- A 股改造（三条实测差异，2026-12-17）：
  1. **一致预期是年度不是季度**（五粮液 2026H2：年度 26 条 vs 季度 3 条；宁德时代 75 vs 2）→ 预测单元用年度 `2025Q4`；
  2. **覆盖窄**（2026-11 连续 3 周：有预测 1,407 只；≥8 家 37、≥5 家 138、≥3 家 412）→ 覆盖门槛放宽到 ≥3–5 家；
  3. **业绩预告/快报提前说掉**（FY2025 快报 1,149 只≈20%）→ `history` 默认检查 `express`/`forecast` 并给 `pre_released` 标记。
- `report_rc` 的 `np` 是券商预测的净利润，本工具与 `income.n_income_attr_p`（归母）对比；口径差异请自行确认（见「限制」）。

## 限制（先看再用）

- 只有**年度**一致预期可用；季度一致预期极薄，不支持季度 surprise 打分；
- `report_rc` 覆盖取决于 Tushare 抓到的券商报告，**不是全量**；`n_orgs` 会低估覆盖；
- `report_rc` 里混着**很老的报告**（`report_date` 可达两三年前）以及**旧报告里 `quarter` 指向未来年度、值全为 NaN 的行**：因此 (a) 全 NaN 的机构不计入 `n_orgs`，(b) CLI 默认 `--max-age-days 365` 丢掉超过一年的旧预测（传 `0` 关闭）；
- `income` 可能含重述：`ann_date_first` 作披露日、取最新一版数值（已在字段注明）；`income` 单位为**元**，本工具已统一换算为**万元**以对齐 `report_rc`；
- 没有 σ 的横截面 floor 计算命令：`apply_sigma_floor` 是工具函数，需要你自己传入 panel 的 σ 中位数；
- token 受 Tushare 服务条款约束：**不要分发原始数据**，缓存目录请勿入库/不要随 repo 发。

## 示例输出（2026-12-17 实测，`600519.SH`，`--years 2021-2025`）

```
      year    ann_date        asof        orgs    cons_rev     act_rev       s_rev     cons_np      act_np        s_np     pre_rel
  2021    20220331    20220324    56  10,902,500  10,619,015     -0.0260   5,204,900   5,246,014      0.0079     True
  ...
  2025    20260417    20260410    57  18,295,000  16,883,810     -0.0771   9,054,900   8,232,007     -0.0909    False
```

`pre_rel=True` 来自 `forecast`（业绩预告，如 2025-01-13）——这些年份的 surprise 已被公司自己提前说掉，做评测要剔掉。

## 开发与测试

```bash
python -m unittest discover -s tests -v
```

## 许可

MIT（仅代码；数据不在本仓库）。
