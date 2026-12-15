# Interpretation guide

How the skill phrases a result, and the mistakes it refuses to repeat.

## Say

- "A 与 B 的均值差为 2.1（95% CI 0.8–3.4），Cohen's d = 0.62（95% CI 0.24–1.00），
  Welch t(58.3) = 3.21，p = 0.002。"
- "Shapiro-Wilk 检验在 A 组 p = 0.02，正态性不成立；因 n 较小改用 Mann-Whitney U。"
- "共检验 4 个指标，已用 Holm 方法校正（校正后 p = 0.008）。"
- "p 接近 0.05 阈值，结论对样本变化敏感；区间跨过 0 时不能排除无差异。"
- "回归系数为观测数据中的条件关联；预测变量间存在相关时单个系数的解释需谨慎。"

## Do not say

- "证明有效 / 证明存在差异" — a test never proves; it gives evidence against a null.
- "p = 0.04，所以差异很大" — significance is not size; report the effect size and CI.
- "两组均值相等（p > 0.05）" — absence of evidence is not evidence of absence; say the
  interval is compatible with effects up to X.
- "n = 各组样本量之和" when the analysis used complete pairs — report the n actually used.
- "正常值范围" for a confidence interval of the mean — the CI is the precision of the
  estimate, not where individuals lie.

## Structure of an interpretation paragraph

1. Design: what is compared, with which grouping or prediction.
2. Quality: n per group after missing values, missing counts, duplicates, outliers.
3. Assumption: normality and variance test results and the resulting choice.
4. Estimate and precision: difference (unit), CI, effect size, its CI.
5. Evidence: statistic, df, exact p, Holm-adjusted p if part of a family.
6. Limits: small n, high missingness, boundary p, interval crossing zero, multiple testing.

## Caveats the skill always adds when true

- a comparison's n is small (< 3 per group) or normality could not be tested;
- the p-value is between 0.01 and 0.05;
- the effect CI crosses 0;
- outliers were flagged (kept);
- missing values were present (no imputation);
- multiple comparisons were made.
