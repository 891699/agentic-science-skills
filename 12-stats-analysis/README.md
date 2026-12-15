# 统计分析与结果解读 · 提交说明

## 好任务

科研人员拿到一张表，问题很具体：两组之间有没有差异，差异有多大，这个结论有多确定，
能不能写进报告。现有工具几分钟就能吐出一串数字，问题出在数字之外：缺失值被当成 0 参与
计算，或整行删除却不说删了多少；异常值没识别就进了均值；三组数据被塞进两样本 t 检验；
正态性和方差齐性从未检验；报告只有 p 值，没有效应量和置信区间；多重比较没校正；
p=0.04 被写成"证明有效"。

本题要求把一个可复跑的统计分析 Skill 做出来：**先看数据，再选方法，同时给出估计、区间、
效应量和证据，并说清楚这个结论能说到哪里**。

## 好作品

**输入**（自动发现）：数据表（CSV/TSV/Excel/JSON/**SQLite**）、数据字典（可选）、
分析规则（`group`/`target`/`outcomes`/`pairs`，JSON 或 Markdown 工单）、`case.json`。

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

**流程**：

1. 读表与类型识别（数值/分类/二值/id；字典可覆盖推断；1/2/3 这类整数编码识别为标签）；
2. 数据质量剖面：缺失（含 `NA`/`ND`/`-`/`-999` 哨兵、数值列里的非数值）、完全重复行、
   IQR 与 z>3 异常值——**不插补**，异常值标记并保留；
3. 自动选择设计：two-group / multi-group / paired / regression / correlation / descriptive，
   并把"为什么选它"写进 `analysis_plan.json`；
4. **先做假设检验**：每组 Shapiro-Wilk、Levene（Brown-Forsythe）；
5. 按"数据 + 设计"选方法：正态且方差齐 → Student t；方差不齐或两组都够大 → Welch t；
   非正态且小样本 → Mann-Whitney U；三组 → ANOVA / Kruskal-Wallis，显著后做事后两两比较；
   配对 → 配对 t 与 Wilcoxon；分类 → χ²/Fisher；相关 → Pearson 与 Spearman；回归 → OLS；
6. 效应量 + 区间：Cohen's d / Hedges' g（自助法 CI，固定种子）、rank-biserial r、η²/ω²、
   ε²、Cramér's V、配对 d、Pearson r（Fisher z）；
7. **Holm 校正**多重比较，原始 p 与校正 p 并列报告；
8. 结果解读：每组均值 → 差值（带单位）→ 区间 → 效应量及其区间 → 统计量、df、精确 p →
   方法依据 → 注意事项；不写"证明"；
9. **自检**：从原始表重新计算描述统计、检查 p ∈ [0,1]、区间是否包含估计值、Holm ≥ 原始 p、
   每个检验的 n 是否与数据一致；任一项不过就把 `result.json` 降级为 `partial`。

**产出**：`result.json`（含 `case_id` 与全部 `output_contract` 字段）、`report.md`、
`descriptives.csv`、`tests.csv`/`tests.json`、`assumptions.json`、`analysis_plan.json`、
`data_profile.json`、`interpretation.md`、`cleaned.csv`、`figures/`、`environment.json`、
`run.log`、`raw/` 快照。

**异常处理**：空表/无表 → `failed` 并说明；某组 n<2 → 不检验并给出原因；组内方差为零 →
报告统计量不可定义并改秩检验；缺失 90% → 用剩余数据并给出有效 n 与警示；正态性无法检验
（n<3）→ 标注；SQLite 打不开/无表 → 记录失败；无字典/规则 → 推断类型并标 `source: inferred`。

## 好效果

**与公开参考值核对（开发期验证，不是正式案例结果）**：

| 数据 | 检验 | 本 Skill 输出 | 公开参考 |
|---|---|---|---|
| Iris | 萼片长度按品种 ANOVA | F(2,147) = **119.265**，p = 1.67e-31 | 119.26 |
| Iris | 整体均值 | 5.843 / 3.054 / 3.759 / 1.199 | 同 |
| Wine | 酒精度按类别 ANOVA | F(2,175) = **135.078**，p = 3.3e-36 | 135.08 |
| Wine | 组均值 | 13.745 / 12.279 / 13.154 | 同 |
| Concrete | 8 特征 OLS，n = 1030 | **R² = 0.6155**，F(8,1021) = 204.27 | R² ≈ 0.6155 |
| Concrete | 系数 | cement 0.1198，slag 0.1038，fly ash 0.0879 | 同 |

**边界用例**（`tools/edge_tests.py`，7 种）：小样本（n=2/组）、零方差、高缺失（>80%）、
无字典无规则、非正态小样本（应选 Mann-Whitney——确实选了）、SQLite 输入、空表——全部产出
结果或如实 `failed`，自检全部 `pass`。

**与基础 Agent 的差别（可复核）**：每个检验旁边写明方法依据与 Shapiro/Levene 的 p 值；
每个比较同时给差值、区间、效应量、p 与校正 p；缺失不插补、异常值不自动删除；报告数字由
`self_check` 从原始表复算。平台可对同一数据对比"仅报 p 值"的基线与本 Skill 的输出。

## 可复现性

输入快照 `raw/`（sha256）、规则与设计 `analysis_plan.json`、假设检验 `assumptions.json`、
每个检验的完整参数 `tests.json`、环境与种子 `environment.json`（Python/numpy/scipy 版本、
bootstrap 种子 20250101）、步骤日志 `run.log`。

## 限制

- 不做因果推断，不做样本量/功效计算，不做多重插补；
- 配对设计需要 `rules.pairs` 指明列对，不自动猜；
- 效应量自助法区间为百分位区间（固定种子），非精确区间；
- 高维表只做数值变量间的相关矩阵（Holm 校正），不逐个建模；
- 图形在 matplotlib 可用时生成，不影响任何数字。
