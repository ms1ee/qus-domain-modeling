"""Statistical helper functions implemented with the standard library."""

import math


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation of a non-empty sequence."""
    values = list(values)
    mu = mean(values)
    variance = sum((v - mu) ** 2 for v in values) / len(values)
    return math.sqrt(variance)


def normal_two_sided_p(z):
    """Two-sided p-value of a standard normal statistic z."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(2000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_cf(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 2000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_cf(a, x)


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, max(statistic, 0.0) / 2.0)
