"""Statistical helper functions implemented with the standard library only."""

import math

_EPS = 1e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation of a non-empty sequence."""
    values = list(values)
    mu = mean(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def z_test_two_sided_p(z):
    """Two-sided p-value for a standard normal statistic z."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi_square_sf(chi2, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if chi2 <= 0:
        return 1.0
    return gammaincc(df / 2.0, chi2 / 2.0)


def gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x, log_prefix)
    return _gamma_continued_fraction(a, x, log_prefix)


def _gamma_series(a, x, log_prefix):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(log_prefix)


def _gamma_continued_fraction(a, x, log_prefix):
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
    return math.exp(log_prefix) * h
