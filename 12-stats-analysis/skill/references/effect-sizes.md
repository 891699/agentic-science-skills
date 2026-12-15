# Effect sizes and intervals by design

| design | effect size | interval | reading |
|---|---|---|---|
| two groups | Cohen's d = (x̄₁−x̄₂)/s_pooled; Hedges' g corrects small-sample bias | percentile bootstrap, B=2000, fixed seed (analytic normal approximation if numpy is missing) | 0.2 small, 0.5 medium, 0.8 large |
| two groups, ranked | rank-biserial r = 1 − 2U/(n₁n₂) | — | proportion of pairs favouring one group |
| 3+ groups | η² = SS_between/SS_total; ω² = bias-corrected | — | share of variance explained |
| 3+ groups, ranked | ε² = (H−k+1)/(N−k) | — | rank-based variance share |
| paired | d_paired = mean(differences)/SD(differences) | mean-difference CI from the paired t | standardised mean change |
| 2 categorical | Cramér's V = √(χ²/(n·(min(r,c)−1))) | — | 0.1/0.3/0.5 small/medium/large |
| correlation | Pearson r (and Spearman ρ) | Fisher z | strength and direction of association |
| regression | coefficient per unit, R², adjusted R² | coefficient CI from the t distribution | change in the outcome per unit of the predictor |

## Reporting rule

A comparison is reported as four things, in this order: the estimate (difference between
groups), the interval, the effect size with its interval, then the test statistic, df and
exact p. A p-value alone is never reported as "the result".

## Interpretation of an effect size

- Cohen's d is in standard-deviation units; it does not carry the measurement's unit. The mean
  difference with its CI carries the unit, so both are always given.
- An interval that includes 0 means the data do not exclude "no difference"; an interval that
  is entirely below the smallest effect of practical interest means the design could not have
  detected one — say which, instead of calling the result "negative".
- η² is biased upward in small samples; use ω² when n is small.
