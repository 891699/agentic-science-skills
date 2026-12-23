# Methods

## Descriptive statistics

- **n**: valid observations (missing, sentinel-coded, empty and non-numeric cells excluded;
  the count excluded is reported next to it).
- **mean and SD**: SD uses the sample denominator `n-1`.
- **median, Q1, Q3**: linear interpolation between order statistics; IQR = Q3 − Q1.
- **skewness**: adjusted Fisher–Pearson `n/((n−1)(n−2)) · Σ((x−x̄)/s)³`.
- **excess kurtosis**: adjusted `n(n+1)/((n−1)(n−2)(n−3)) · Σ((x−x̄)/s)⁴ − 3(n−1)²/((n−2)(n−3))`.
- **mean CI**: `x̄ ± t_{1−α/2, n−1} · s/√n`.

## Assumption checks

| check | statistic | when |
|---|---|---|
| normality | Shapiro-Wilk (n ≤ 5000), D'Agostino K² (n > 5000) | per group, per outcome |
| equal variance | Levene, median-centred (Brown–Forsythe) | across the groups being compared |

p > 0.05 is read as "no evidence against the assumption" — never as proof that it holds.

## Test selection

| design | assumption result | test |
|---|---|---|
| 2 groups | normal + equal variance | Student t, df = n₁+n₂−2 |
| 2 groups | normal + unequal variance | Welch t, Welch–Satterthwaite df |
| 2 groups | non-normal, min n < 20 | Mann–Whitney U |
| 2 groups | non-normal, both n ≥ 20 | Welch t (robust by CLT), flagged |
| 3+ groups | normal + equal variance | one-way ANOVA |
| 3+ groups | non-normal, min n < 20 | Kruskal–Wallis |
| 3+ groups | normal, unequal variance | ANOVA, Levene failure reported |
| paired | normal differences | paired t (also Wilcoxon signed-rank reported) |
| 2 categorical | — | chi-square; Fisher exact when 2×2 and a cell < 5 |
| correlation | — | Pearson + Spearman, Fisher-z 95% CI for Pearson |
| numeric target | — | OLS with coefficient SE, t, p, CI; R², adjusted R², F |

## Formulas

- Student t: `t = (x̄₁ − x̄₂) / √(s_p²(1/n₁ + 1/n₂))`, `s_p² = ((n₁−1)s₁² + (n₂−1)s₂²)/(n₁+n₂−2)`.
- Welch: `t = (x̄₁ − x̄₂)/√(s₁²/n₁ + s₂²/n₂)`,
  `df = (s₁²/n₁ + s₂²/n₂)² / ((s₁²/n₁)²/(n₁−1) + (s₂²/n₂)²/(n₂−1))`.
- ANOVA: `F = MS_between / MS_within`, `df = (k−1, N−k)`,
  `η² = SS_between / SS_total`, `ω² = (SS_between − (k−1)MS_within)/(SS_total + MS_within)`.
- Kruskal–Wallis `H` with `df = k−1`; `ε² = (H − k + 1)/(N − k)`.
- Mann–Whitney: two-sided p from the exact/continuity-corrected distribution;
  `rank-biserial r = 1 − 2U/(n₁n₂)`.
- Pearson: `t = r√(n−2)/√(1−r²)`; CI via Fisher z with `SE = 1/√(n−3)`.
- Spearman: Pearson on average ranks.
- OLS: `β = (XᵀX)⁻¹Xᵀy`; `SE(β_j) = √(s²·[(XᵀX)⁻¹]_jj)`,
  `s² = SSE/(n−p−1)`; `F = (SSR/p)/(SSE/(n−p−1))`.
- Holm: sort p ascending, multiply the i-th by (m−i+1), keep the running maximum, cap at 1.

## Multiple comparisons

The family is the set of primary tests in the design (for example all outcomes compared
across the same grouping, or all predictors of one target). Holm-adjusted p is reported next
to the raw p for every test; the report states the family size.

## What is not done

No imputation, no automatic outlier removal, no model selection by p-value shopping, no
causal claims from observational data.


## Regression diagnostics (round 2)

With design matrix X (intercept + predictors) and residuals e = y − Xβ:

- **VIF** of predictor j: regress x_j on the other predictors, VIF_j = 1/(1−R²_j); > 5 is
  flagged.
- **Residual normality**: Shapiro–Wilk (D'Agostino K² when n > 5000; n < 20 cannot be
  checked); p < 0.05 is flagged as "t/F p-values are approximate".
- **Breusch–Pagan**: regress e² on the predictors; LM = n·R² ~ chi-square(df = k); p < 0.05
  flags unequal variance.
- **Leverage**: h_ii = x_iᵀ(XᵀX)⁻¹x_i; mean k/n; count above 2k/n reported.
- **Cook's distance**: D_i = e_i²/(k·s²) · h_ii/(1−h_ii)²; 4/n rule reported together with
  the maximum and the count above it.

## Categorical outcome by group (round 2)

For a categorical column with c levels against a group with g levels: form the g×c table on
complete pairs; chi-square test; Fisher exact when g = c = 2 and a cell count is < 5; report
Cramér's V = sqrt(χ²/(n·(min(g,c)−1))). The result is written to `group_categorical` and
tested in the self-check (table non-empty, p in [0, 1]).

## Significance brackets and panels (round 2)

Box panels show Holm-adjusted pairwise Welch t-tests (p_holm < 0.05) as brackets above the
boxes; a multi-panel overview repeats each box + strip panel with letters A–D and its own
test p when 2–4 numeric outcomes have a primary test.
