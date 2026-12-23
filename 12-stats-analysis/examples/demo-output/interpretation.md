- 设计：按 group 分组比较 2 个数值指标（设计判断：rules.group；组数 3）。
- ANOVA：统计量 = 10.8，df = 2, 82，p < 0.0001（Holm 校正后 p = 0.0001） η² = 0.208：组别解释了约 20.8% 的总变异。 方法依据：Shapiro rejects normality but all groups are large (n>=20); ANOVA is robust。 注意：正态性/方差齐性检验未通过，已按上面规则改用稳健方法或保守判读。
- [事后比较 score] Control vs HighDose：均值差 -4.69，p = 0.0003，Holm p = 0.0005983，Cohen's d = -1.07 (95% CI [-3.25, -0.319])。
- [事后比较 score] Control vs LowDose：均值差 -1.68，p = 0.1596，Holm p = 0.1596，Cohen's d = -0.385 (95% CI [-1.79, 0.133])。
- [事后比较 score] HighDose vs LowDose：均值差 3.01，p < 0.0001，Holm p = 5.385e-05，Cohen's d = 1.25 (95% CI [0.757, 1.9])。
- ANOVA：统计量 = 0.438，df = 2, 87，p = 0.6468（Holm 校正后 p = 0.6468） η² = 0.00997：组别解释了约 1.0% 的总变异。 方法依据：all groups pass Shapiro and Levene。
- [分类结局 sex × group] chi-square：statistic=0，p = 1.0000，Cramér's V=0。

## 需要人工确认

- 共检验 2 个假设，已用 Holm 方法校正多重比较；未校正的 p 值不能单独作为显著证据。
- score：假设检验未通过（Shapiro/Levene），已改用稳健方法或需保守解读。
- score：IQR 规则标出 1 个可疑值（行 [46]），主分析保留它们，可另行复核；不自动删除。
- age：IQR 规则标出 3 个可疑值（行 [37, 72, 86]），主分析保留它们，可另行复核；不自动删除。
