# 统计分析与结果解读报告

本报告由 Skill 自动生成；报告中的样本量、均值与显著性可由 `result.json` 与 `tests.json` 复算（见第 6 节自检）。

## 1. 输入与设计

- 数据: `measurements.csv` rows=90 cols=5
- 设计: multi-group；分组列 = group；目标列 = 无；数值变量 = score, age
- 选择依据: rules.group
- 显著性水平 α = 0.05；多重比较校正 = Holm

## 2. 数据质量

- 缺失: score:5
- IQR 异常值（保留并标记）: score:1, age:3

## 3. 描述统计

| 变量 | n | 缺失 | 均值 | SD | 中位数 | Q1 | Q3 | 均值 95% CI |
|---|---|---|---|---|---|---|---|---|
| score | 85 | 5 | 12.94 | 4.249 | 12.45 | 10.55 | 15.1 | [12.02, 13.86] |
| age | 90 | 0 | 39.85 | 7.608 | 41.5 | 35.88 | 44.9 | [38.25, 41.44] |

## 4. 统计检验

- **score**（ANOVA）: Shapiro rejects normality but all groups are large (n>=20); ANOVA is robust
  - statistic=10.783493373003983, df=[2, 82], p=6.954933424014197e-05, p_holm=0.00013909866848028395
- **事后比较**（score，pairwise Welch t + Holm）: Control vs HighDose p=0.0002992; Control vs LowDose p=0.1596; HighDose vs LowDose p=1.795e-05
- **age**（ANOVA）: all groups pass Shapiro and Levene
  - statistic=0.4378793145895947, df=[2, 87], p=0.646818140441372, p_holm=0.646818140441372

## 5. 结果解读

- 设计：按 group 分组比较 2 个数值指标（设计判断：rules.group；组数 3）。
- ANOVA：统计量 = 10.8，df = 2, 82，p < 0.0001（Holm 校正后 p = 0.0001） η² = 0.208：组别解释了约 20.8% 的总变异。 方法依据：Shapiro rejects normality but all groups are large (n>=20); ANOVA is robust。 注意：正态性/方差齐性检验未通过，已按上面规则改用稳健方法或保守判读。
- [事后比较 score] Control vs HighDose：均值差 -4.69，p = 0.0003，Holm p = 0.0005983，Cohen's d = -1.07 (95% CI [-3.25, -0.319])。
- [事后比较 score] Control vs LowDose：均值差 -1.68，p = 0.1596，Holm p = 0.1596，Cohen's d = -0.385 (95% CI [-1.79, 0.133])。
- [事后比较 score] HighDose vs LowDose：均值差 3.01，p < 0.0001，Holm p = 5.385e-05，Cohen's d = 1.25 (95% CI [0.757, 1.9])。
- ANOVA：统计量 = 0.438，df = 2, 87，p = 0.6468（Holm 校正后 p = 0.6468） η² = 0.00997：组别解释了约 1.0% 的总变异。 方法依据：all groups pass Shapiro and Levene。

**需要人工确认 / 限制**

- 分析前删除了 1 行完全重复记录（保留首次出现）。
- 未进行插补：缺失值按完整观测参与各分析，未补 0 或均值。
- 相关与回归为观测数据上的关联，不提供因果解释。
- 异常值按 IQR 规则标记并保留；未自动剔除，敏感性分析需人工确认。
- 共检验 2 个假设，已用 Holm 方法校正多重比较；未校正的 p 值不能单独作为显著证据。
- score：假设检验未通过（Shapiro/Levene），已改用稳健方法或需保守解读。
- score：IQR 规则标出 1 个可疑值（行 [46]），主分析保留它们，可另行复核；不自动删除。
- age：IQR 规则标出 3 个可疑值（行 [37, 72, 86]），主分析保留它们，可另行复核；不自动删除。

## 6. 自检

- 结论: **pass**（3 项检查）
