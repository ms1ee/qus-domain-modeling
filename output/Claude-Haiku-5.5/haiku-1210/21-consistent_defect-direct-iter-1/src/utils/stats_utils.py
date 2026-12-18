"""Statistical helpers (standard library only) used by the fairness report."""

import math
import statistics

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 1000


def two_sided_p_from_z(z):
    """Two-sided p-value of a standard normal z statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample_values, population_values):
    """One-sample Z-test of the sample mean against the population mean.

    Returns (z statistic, two-sided p-value).
    """
    n = len(sample_values)
    if n == 0 or len(population_values) < 2:
        return 0.0, 1.0
    mu = statistics.fmean(population_values)
    sigma = statistics.pstdev(population_values)
    if sigma == 0:
        return 0.0, 1.0
    z = (statistics.fmean(sample_values) - mu) / (sigma / math.sqrt(n))
    return z, two_sided_p_from_z(z)


def _gamma_p_series(a, x):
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


def _gamma_q_continued_fraction(a, x):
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


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0 or x < 0:
        raise ValueError("Invalid arguments for regularized_gamma_q")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0 or x <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, x / 2.0)))
