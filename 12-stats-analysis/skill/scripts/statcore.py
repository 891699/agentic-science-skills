#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Statistical core: distributions, tests, effect sizes, intervals, OLS.

numpy/scipy are used when present (the runtime ships scientific Python); every function
also has a dependency-free path so the skill still runs on a bare Python. Each test returns
the statistic, the degrees of freedom, the p-value and the design it assumed, because a
number without its design cannot be reviewed.
"""

from __future__ import annotations

import math
import statistics
from itertools import combinations

try:
    import numpy as _np  # type: ignore
except Exception:  # noqa: BLE001
    _np = None

try:
    from scipy import stats as _sp  # type: ignore
except Exception:  # noqa: BLE001
    _sp = None

SEED = 20250101


# --------------------------------------------------------------------------- distributions
def _betacf(a: float, b: float, x: float) -> float:
    max_iter = 200
    eps = 3e-14
    fpmin = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularised incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_beta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(ln_beta + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def gammainc_lower(a: float, x: float) -> float:
    """Regularised lower incomplete gamma P(a, x)."""
    if x <= 0:
        return 0.0
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(500):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        return total * math.exp(-x + a * math.log(x) - math.lgamma(a))
    # continued fraction for Q, then P = 1 - Q
    b = x + 1.0 - a
    c = 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    q = math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
    return 1.0 - q


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def norm_sf(z: float) -> float:
    return 1.0 - norm_cdf(z)


def norm_ppf(p: float) -> float:
    return statistics.NormalDist().inv_cdf(p)


def t_sf_two(t: float, df: float) -> float:
    if df <= 0:
        return float("nan")
    if _sp is not None:
        return float(2.0 * _sp.t.sf(abs(t), df))
    x = df / (df + t * t)
    return betainc(df / 2.0, 0.5, x)


def t_ppf(p: float, df: float) -> float:
    if _sp is not None:
        return float(_sp.t.ppf(p, df))
    return _bisect_ppf(lambda value: 1.0 - t_sf_two(value, df) / 2.0, p, 0.0, 1e4)


def f_sf(f_value: float, df1: float, df2: float) -> float:
    if f_value <= 0:
        return 1.0
    if _sp is not None:
        return float(_sp.f.sf(f_value, df1, df2))
    x = df2 / (df2 + df1 * f_value)
    return betainc(df2 / 2.0, df1 / 2.0, x)


def chi2_sf(x: float, df: float) -> float:
    if _sp is not None:
        return float(_sp.chi2.sf(x, df))
    return 1.0 - gammainc_lower(df / 2.0, x / 2.0)


def _bisect_ppf(cdf, target: float, low: float, high: float, tol: float = 1e-10) -> float:
    for _ in range(200):
        mid = (low + high) / 2.0
        if cdf(mid) < target:
            low = mid
        else:
            high = mid
        if high - low < tol:
            break
    return (low + high) / 2.0


# --------------------------------------------------------------------------- descriptives
def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else float("nan")


def sd(values: list[float]) -> float:
    return statistics.stdev(values) if len(values) > 1 else float("nan")


def median(values: list[float]) -> float:
    return statistics.median(values) if values else float("nan")


def quantile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    if _np is not None:
        return float(_np.percentile(ordered, q * 100.0))
    position = (len(ordered) - 1) * q
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return ordered[int(position)]
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def skew(values: list[float]) -> float:
    n = len(values)
    if n < 3:
        return float("nan")
    m = mean(values)
    s = sd(values)
    if s == 0:
        return 0.0
    return sum(((x - m) / s) ** 3 for x in values) * n / ((n - 1) * (n - 2))


def kurtosis_excess(values: list[float]) -> float:
    n = len(values)
    if n < 4:
        return float("nan")
    m = mean(values)
    s = sd(values)
    if s == 0:
        return 0.0
    m4 = sum(((x - m) / s) ** 4 for x in values)
    return m4 * n * (n + 1) / ((n - 1) * (n - 2) * (n - 3)) - 3 * (n - 1) ** 2 / ((n - 2) * (n - 3))


def describe(values: list[float], confidence: float = 0.95) -> dict:
    n = len(values)
    out = {"n": n, "missing": None}
    if n == 0:
        return out
    out.update({
        "mean": mean(values), "sd": sd(values), "sem": (sd(values) / math.sqrt(n)) if n > 1 else None,
        "median": median(values), "q1": quantile(values, 0.25), "q3": quantile(values, 0.75),
        "min": min(values), "max": max(values),
        "skew": skew(values), "kurtosis_excess": kurtosis_excess(values),
    })
    out["iqr"] = out["q3"] - out["q1"]
    out["ci_mean"] = ci_mean(values, confidence)
    return out


def ci_mean(values: list[float], confidence: float = 0.95) -> dict:
    n = len(values)
    if n < 2:
        return {"low": None, "high": None, "level": confidence}
    s = sd(values)
    se = s / math.sqrt(n)
    if se == 0:
        return {"low": mean(values), "high": mean(values), "level": confidence}
    tcrit = t_ppf(1.0 - (1.0 - confidence) / 2.0, n - 1)
    m = mean(values)
    return {"low": m - tcrit * se, "high": m + tcrit * se, "level": confidence,
            "df": n - 1, "method": "Student t"}


# --------------------------------------------------------------------------- assumption tests
def normality_test(values: list[float]) -> dict:
    n = len(values)
    if n < 3:
        return {"test": "none", "p": None, "note": "n<3, normality cannot be checked"}
    if _sp is not None:
        try:
            if n <= 5000:
                stat, p = _sp.shapiro(values)
                return {"test": "Shapiro-Wilk", "statistic": float(stat), "p": float(p), "n": n}
            stat, p = _sp.normaltest(values)
            return {"test": "D'Agostino K2", "statistic": float(stat), "p": float(p), "n": n}
        except Exception:  # noqa: BLE001
            pass
    # fallback: D'Agostino-Pearson K2
    if n < 20:
        return {"test": "none", "p": None, "note": f"n={n}<20 and scipy unavailable"}
    z1 = _dagostino_skew_z(values)
    z2 = _dagostino_kurt_z(values)
    k2 = z1 * z1 + z2 * z2
    return {"test": "D'Agostino K2", "statistic": k2, "p": chi2_sf(k2, 2), "n": n}


def _dagostino_skew_z(values: list[float]) -> float:
    n = len(values)
    g1 = skew(values)
    y = g1 * math.sqrt((n + 1) * (n + 3) / (6.0 * (n - 2)))
    beta2 = 3.0 * (n * n + 27 * n - 70) * (n + 1) * (n + 3) / ((n - 2) * (n + 5) * (n + 7) * (n + 9))
    w2 = -1.0 + math.sqrt(2.0 * (beta2 - 1.0))
    delta = 1.0 / math.sqrt(math.log(math.sqrt(w2)))
    alpha = math.sqrt(2.0 / (w2 - 1.0))
    return delta * math.log(y / alpha + math.sqrt((y / alpha) ** 2 + 1.0))


def _dagostino_kurt_z(values: list[float]) -> float:
    n = len(values)
    b2 = kurtosis_excess(values) + 3.0
    e = 3.0 * (n - 1) / (n + 1)
    v = 24.0 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5))
    x = (b2 - e) / math.sqrt(v)
    sqrt_beta1 = (6.0 * (n * n - 5 * n + 2) / ((n + 7) * (n + 9)) *
                  math.sqrt(6.0 * (n + 3) * (n + 5) / (n * (n - 2) * (n - 3))))
    a = 6.0 + 8.0 / sqrt_beta1 * (2.0 / sqrt_beta1 + math.sqrt(1.0 + 4.0 / (sqrt_beta1 ** 2)))
    term = (1.0 - 2.0 / a) / (1.0 + x * math.sqrt(2.0 / (a - 4.0)))
    if abs(term) >= 1.0:
        return 0.0
    return (1.0 - 2.0 / (9.0 * a) - ((1.0 - 2.0 / a) / (1.0 + x * math.sqrt(2.0 / (a - 4.0))))
            ** (1.0 / 3.0)) / math.sqrt(2.0 / (9.0 * a))


def levene_test(groups: list[list[float]]) -> dict:
    if len(groups) < 2:
        return {"test": "Levene", "p": None}
    if _sp is not None:
        stat, p = _sp.levene(*groups, center="median")
        return {"test": "Levene (Brown-Forsythe)", "statistic": float(stat), "p": float(p)}
    devs = [[abs(x - median(group)) for x in group] for group in groups]
    anova = anova_oneway(devs)
    return {"test": "Levene (Brown-Forsythe)", "statistic": anova.get("statistic"),
            "p": anova.get("p")}


# --------------------------------------------------------------------------- tests
def ttest_ind(x: list[float], y: list[float], equal_var: bool = True,
              confidence: float = 0.95) -> dict:
    nx, ny = len(x), len(y)
    if nx < 2 or ny < 2:
        return {"test": "t-test", "p": None, "note": "group size < 2"}
    mx, my = mean(x), mean(y)
    vx, vy = sd(x) ** 2, sd(y) ** 2
    diff = mx - my
    if equal_var:
        df = nx + ny - 2
        sp2 = ((nx - 1) * vx + (ny - 1) * vy) / df
        se = math.sqrt(sp2 * (1.0 / nx + 1.0 / ny))
        method = "Student t (pooled variance)"
    else:
        se2 = vx / nx + vy / ny
        se = math.sqrt(se2)
        num = se2 ** 2
        den = ((vx / nx) ** 2) / (nx - 1) + ((vy / ny) ** 2) / (ny - 1)
        df = num / den if den > 0 else nx + ny - 2
        method = "Welch t (unequal variance)"
    if se == 0:
        return {"test": method, "statistic": None, "df": df, "p": None,
                "note": "zero variance in both groups; statistic undefined"}
    t_stat = diff / se
    p = t_sf_two(t_stat, df)
    tcrit = t_ppf(1.0 - (1.0 - confidence) / 2.0, df)
    return {"test": method, "statistic": t_stat, "df": df, "p": p,
            "difference": diff, "se": se,
            "ci_difference": {"low": diff - tcrit * se, "high": diff + tcrit * se,
                              "level": confidence},
            "n": [nx, ny], "means": [mx, my], "sds": [math.sqrt(vx), math.sqrt(vy)],
            "equal_var": equal_var}


def ttest_rel(x: list[float], y: list[float], confidence: float = 0.95) -> dict:
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    n = len(pairs)
    if n < 2:
        return {"test": "paired t", "p": None, "note": "fewer than 2 pairs"}
    diffs = [a - b for a, b in pairs]
    m = mean(diffs)
    s = sd(diffs)
    se = s / math.sqrt(n)
    if se == 0:
        return {"test": "paired t", "p": None, "note": "zero SD of differences"}
    t_stat = m / se
    p = t_sf_two(t_stat, n - 1)
    tcrit = t_ppf(1.0 - (1.0 - confidence) / 2.0, n - 1)
    return {"test": "paired t", "statistic": t_stat, "df": n - 1, "p": p,
            "mean_difference": m, "se": se,
            "ci_difference": {"low": m - tcrit * se, "high": m + tcrit * se, "level": confidence},
            "n": n, "sd_difference": s}


def anova_oneway(groups: list[list[float]], confidence: float = 0.95) -> dict:
    k = len(groups)
    sizes = [len(group) for group in groups]
    n = sum(sizes)
    if k < 2 or n <= k:
        return {"test": "one-way ANOVA", "p": None, "note": "not enough groups or observations"}
    grand = mean([value for group in groups for value in group])
    ss_between = sum(len(group) * (mean(group) - grand) ** 2 for group in groups)
    ss_within = sum((value - mean(group)) ** 2 for group in groups for value in group)
    df1, df2 = k - 1, n - k
    if ss_within == 0:
        return {"test": "one-way ANOVA", "p": None, "df": [df1, df2],
                "note": "within-group variance is zero"}
    ms_between, ms_within = ss_between / df1, ss_within / df2
    f_stat = ms_between / ms_within
    p = f_sf(f_stat, df1, df2)
    eta2 = ss_between / (ss_between + ss_within) if (ss_between + ss_within) > 0 else None
    return {"test": "one-way ANOVA", "statistic": f_stat, "df": [df1, df2], "p": p,
            "n": n, "k": k, "ss_between": ss_between, "ss_within": ss_within,
            "eta_squared": eta2,
            "omega_squared": (ss_between - df1 * ms_within) /
                             (ss_between + ss_within + ms_within) if (ss_between + ss_within + ms_within) > 0 else None}


def kruskal_test(groups: list[list[float]]) -> dict:
    if _sp is not None:
        try:
            stat, p = _sp.kruskal(*groups)
            n = sum(len(group) for group in groups)
            k = len(groups)
            epsilon = (stat - k + 1) / (n - k) if n > k else None
            return {"test": "Kruskal-Wallis", "statistic": float(stat), "df": k - 1,
                    "p": float(p), "n": n, "epsilon_squared": epsilon}
        except Exception as error:  # noqa: BLE001
            return {"test": "Kruskal-Wallis", "p": None, "note": str(error)[:120]}
    return {"test": "Kruskal-Wallis", "p": None, "note": "scipy unavailable for the rank test"}


def mann_whitney(x: list[float], y: list[float]) -> dict:
    if _sp is not None:
        try:
            stat, p = _sp.mannwhitneyu(x, y, alternative="two-sided")
            nx, ny = len(x), len(y)
            rank_biserial = 1.0 - 2.0 * float(stat) / (nx * ny)
            return {"test": "Mann-Whitney U", "statistic": float(stat),
                    "u": float(stat), "p": float(p), "n": [nx, ny],
                    "rank_biserial_r": rank_biserial}
        except Exception as error:  # noqa: BLE001
            return {"test": "Mann-Whitney U", "p": None, "note": str(error)[:120]}
    return {"test": "Mann-Whitney U", "p": None, "note": "scipy unavailable"}


def wilcoxon_test(x: list[float], y: list[float]) -> dict:
    diffs = [a - b for a, b in zip(x, y) if a != b]
    if _sp is not None:
        try:
            stat, p = _sp.wilcoxon(diffs)
            return {"test": "Wilcoxon signed-rank", "statistic": float(stat), "p": float(p),
                    "n_pairs": len(diffs)}
        except Exception as error:  # noqa: BLE001
            return {"test": "Wilcoxon signed-rank", "p": None, "note": str(error)[:120]}
    return {"test": "Wilcoxon signed-rank", "p": None, "note": "scipy unavailable"}


def chi2_contingency(table: list[list[float]]) -> dict:
    if _sp is not None:
        try:
            chi2, p, dof, expected = _sp.chi2_contingency(table)
            n = sum(sum(row) for row in table)
            k = min(len(table), len(table[0])) - 1
            cramers_v = math.sqrt(chi2 / (n * k)) if n * k > 0 else None
            return {"test": "chi-square", "statistic": float(chi2), "df": int(dof),
                    "p": float(p), "n": n, "cramers_v": cramers_v,
                    "expected_min": float(min(min(row) for row in expected))}
        except Exception as error:  # noqa: BLE001
            return {"test": "chi-square", "p": None, "note": str(error)[:120]}
    return {"test": "chi-square", "p": None, "note": "scipy unavailable"}


def fisher_exact(table: list[list[int]]) -> dict:
    if _sp is not None and len(table) == 2 and len(table[0]) == 2:
        try:
            odds, p = _sp.fisher_exact(table)
            return {"test": "Fisher exact", "odds_ratio": float(odds), "p": float(p)}
        except Exception as error:  # noqa: BLE001
            return {"test": "Fisher exact", "p": None, "note": str(error)[:120]}
    return {"test": "Fisher exact", "p": None, "note": "requires a 2x2 table"}


def pearson(x: list[float], y: list[float], confidence: float = 0.95) -> dict:
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    n = len(pairs)
    if n < 3:
        return {"test": "Pearson r", "p": None, "note": "fewer than 3 pairs"}
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = mean(xs), mean(ys)
    sx, sy = sd(xs), sd(ys)
    if sx == 0 or sy == 0:
        return {"test": "Pearson r", "p": None, "note": "zero variance, correlation undefined"}
    r = sum((a - mx) * (b - my) for a, b in pairs) / ((n - 1) * sx * sy)
    r = max(-1.0, min(1.0, r))
    if abs(r) >= 1.0:
        return {"test": "Pearson r", "statistic": r, "p": 0.0, "n": n}
    t_stat = r * math.sqrt((n - 2) / (1.0 - r * r))
    p = t_sf_two(t_stat, n - 2)
    z = math.atanh(r)
    zcrit = norm_ppf(1.0 - (1.0 - confidence) / 2.0)
    se_z = 1.0 / math.sqrt(n - 3) if n > 3 else None
    ci = None
    if se_z:
        ci = {"low": math.tanh(z - zcrit * se_z), "high": math.tanh(z + zcrit * se_z),
              "level": confidence, "method": "Fisher z"}
    return {"test": "Pearson r", "statistic": r, "p": p, "n": n, "ci": ci,
            "r_squared": r * r}


def spearman(x: list[float], y: list[float]) -> dict:
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    if len(pairs) < 3:
        return {"test": "Spearman rho", "p": None, "note": "fewer than 3 pairs"}
    if _sp is not None:
        try:
            rho, p = _sp.spearmanr([p[0] for p in pairs], [p[1] for p in pairs])
            return {"test": "Spearman rho", "statistic": float(rho), "p": float(p), "n": len(pairs)}
        except Exception as error:  # noqa: BLE001
            return {"test": "Spearman rho", "p": None, "note": str(error)[:120]}
    return {"test": "Spearman rho", "p": None, "note": "scipy unavailable"}


def ols(x_columns: dict[str, list[float]], y: list[float], confidence: float = 0.95) -> dict:
    names = list(x_columns)
    n = len(y)
    if n < len(names) + 2:
        return {"test": "OLS", "p": None, "note": "not enough observations for the design"}
    rows = []
    for i in range(n):
        rows.append([1.0] + [x_columns[name][i] for name in names])
    p = len(names) + 1
    xtx = [[sum(rows[k][i] * rows[k][j] for k in range(n)) for j in range(p)] for i in range(p)]
    xty = [sum(rows[k][i] * y[k] for k in range(n)) for i in range(p)]
    try:
        beta = _solve(xtx, xty)
    except Exception as error:  # noqa: BLE001
        return {"test": "OLS", "p": None, "note": f"singular design: {error}"}
    fitted = [sum(beta[j] * rows[k][j] for j in range(p)) for k in range(n)]
    residuals = [y[k] - fitted[k] for k in range(n)]
    sse = sum(r * r for r in residuals)
    ybar = mean(y)
    sst = sum((value - ybar) ** 2 for value in y)
    df_resid = n - p
    s2 = sse / df_resid if df_resid > 0 else float("nan")
    r2 = 1.0 - sse / sst if sst > 0 else float("nan")
    adj = 1.0 - (1.0 - r2) * (n - 1) / df_resid if df_resid > 0 else float("nan")
    # inverse of X'X via Gauss-Jordan
    try:
        inv = _invert(xtx)
    except Exception:  # noqa: BLE001
        inv = None
    tcrit = t_ppf(1.0 - (1.0 - confidence) / 2.0, df_resid) if df_resid > 0 else None
    coefs = []
    for j, name in enumerate(["intercept"] + names):
        se = math.sqrt(max(0.0, s2 * inv[j][j])) if inv else None
        t_val = beta[j] / se if se else None
        p_val = t_sf_two(t_val, df_resid) if (t_val is not None and df_resid > 0) else None
        ci = None
        if se and tcrit:
            ci = {"low": beta[j] - tcrit * se, "high": beta[j] + tcrit * se, "level": confidence}
        coefs.append({"term": name, "estimate": beta[j], "se": se, "t": t_val, "p": p_val,
                      "ci": ci})
    # overall F
    ssr = sst - sse
    f_stat = (ssr / (p - 1)) / s2 if s2 and s2 > 0 and p > 1 else None
    f_p = f_sf(f_stat, p - 1, df_resid) if f_stat else None
    return {"test": "OLS", "n": n, "p": p - 1, "df_resid": df_resid,
            "r_squared": r2, "adj_r_squared": adj, "f": f_stat, "f_p": f_p,
            "coefficients": coefs, "residual_sd": math.sqrt(s2) if s2 == s2 else None,
            "residuals": residuals}


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    if _np is not None:
        return [float(v) for v in _np.linalg.solve(_np.array(matrix, dtype=float),
                                                   _np.array(vector, dtype=float))]
    n = len(vector)
    aug = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("singular matrix")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        factor = aug[col][col]
        aug[col] = [value / factor for value in aug[col]]
        for row in range(n):
            if row != col and aug[row][col] != 0:
                keep = aug[row][col]
                aug[row] = [aug[row][k] - keep * aug[col][k] for k in range(n + 1)]
    return [aug[i][n] for i in range(n)]


def _invert(matrix: list[list[float]]) -> list[list[float]]:
    n = len(matrix)
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("singular matrix")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        factor = aug[col][col]
        aug[col] = [value / factor for value in aug[col]]
        for row in range(n):
            if row != col and aug[row][col] != 0:
                keep = aug[row][col]
                aug[row] = [aug[row][j] - keep * aug[col][j] for j in range(2 * n)]
    return [row[n:] for row in aug]


# --------------------------------------------------------------------------- effect sizes
def cohen_d(x: list[float], y: list[float], confidence: float = 0.95,
            seed: int = SEED, bootstrap: int = 2000) -> dict:
    nx, ny = len(x), len(y)
    if nx < 2 or ny < 2:
        return {"d": None, "note": "group size < 2"}
    vx, vy = sd(x) ** 2, sd(y) ** 2
    sp = math.sqrt(((nx - 1) * vx + (ny - 1) * vy) / (nx + ny - 2))
    if sp == 0:
        return {"d": None, "note": "pooled SD is zero"}
    d = (mean(x) - mean(y)) / sp
    correction = 1.0 - 3.0 / (4.0 * (nx + ny) - 9.0)
    g = d * correction
    # bootstrap CI (fixed seed, recorded in the result)
    if _np is not None and bootstrap:
        rng = _np.random.default_rng(seed)
        xs, ys = _np.array(x), _np.array(y)
        draws = []
        for _ in range(bootstrap):
            a = rng.choice(xs, size=nx, replace=True)
            b = rng.choice(ys, size=ny, replace=True)
            va, vb = a.std(ddof=1) ** 2, b.std(ddof=1) ** 2
            sp_b = math.sqrt(((nx - 1) * va + (ny - 1) * vb) / (nx + ny - 2))
            if sp_b > 0:
                draws.append((a.mean() - b.mean()) / sp_b)
        if draws:
            low = float(_np.percentile(draws, 100 * (1 - confidence) / 2))
            high = float(_np.percentile(draws, 100 * (1 + confidence) / 2))
            return {"d": d, "hedges_g": g, "pooled_sd": sp,
                    "ci": {"low": low, "high": high, "level": confidence,
                           "method": f"percentile bootstrap, B={bootstrap}, seed={seed}"}}
    # analytic SE (Hedges & Olkin)
    se = math.sqrt((nx + ny) / (nx * ny) + d * d / (2.0 * (nx + ny)))
    zcrit = norm_ppf(1.0 - (1.0 - confidence) / 2.0)
    return {"d": d, "hedges_g": g, "pooled_sd": sp,
            "ci": {"low": d - zcrit * se, "high": d + zcrit * se, "level": confidence,
                   "method": "normal approximation"}}


def rank_biserial_from_u(u: float, nx: int, ny: int) -> float:
    return 1.0 - 2.0 * u / (nx * ny)


def holm(p_values: list[float]) -> list[float]:
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [None] * m
    running = 0.0
    for rank, index in enumerate(order):
        value = min(1.0, (m - rank) * p_values[index])
        running = max(running, value)
        adjusted[index] = running
    return adjusted


def wilson_interval(successes: int, n: int, confidence: float = 0.95) -> dict:
    if n == 0:
        return {"low": None, "high": None}
    z = norm_ppf(1.0 - (1.0 - confidence) / 2.0)
    phat = successes / n
    denom = 1 + z * z / n
    centre = (phat + z * z / (2 * n)) / denom
    half = z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n)) / denom
    return {"low": max(0.0, centre - half), "high": min(1.0, centre + half), "level": confidence,
            "method": "Wilson"}
