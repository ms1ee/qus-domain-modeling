"""Statistical helpers implemented with the standard library only.

Provides:
  - Z-test for a sample mean against a population mean (known/estimated population sigma,
    normal approximation, two-sided p-value)
  - Chi-squared goodness-of-fit test (p-value via regularized upper incomplete gamma)
"""

import math
import statistics

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series (valid for x < a + 1)."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gamma_q(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, _gamma_cf(a, x))


def normal_two_sided_p(z_value):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_mean(sample, population_mean, population_sd):
    """
    Two-sided one-sample Z-test of the sample mean against population_mean.
    Uses the population standard deviation. Returns a dict or None if not computable.
    """
    n = len(sample)
    if n < 1 or population_sd is None or population_sd <= 0:
        return None
    sample_mean = statistics.mean(sample)
    z_value = (sample_mean - population_mean) / (population_sd / math.sqrt(n))
    return {
        "n": n,
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "population_sd": population_sd,
        "z": z_value,
        "p_value": normal_two_sided_p(z_value),
    }


def chi_square_test(observed, expected):
    """
    Chi-squared goodness-of-fit test.
    Returns a dict or None if degrees of freedom < 1 or inputs are inconsistent.
    """
    if len(observed) != len(expected):
        return None
    df = len(observed) - 1
    if df < 1:
        return None
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        chi2 += (o - e) ** 2 / e
    p_value = gamma_q(df / 2.0, chi2 / 2.0)
    return {"chi2": chi2, "df": df, "p_value": p_value}
