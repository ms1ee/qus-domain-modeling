"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    """Arithmetic mean of a non-empty iterable."""
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def population_std(values, mu=None):
    """Population standard deviation."""
    values = list(values)
    if not values:
        return 0.0
    if mu is None:
        mu = mean(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def two_sided_p_from_z(z):
    """Two-sided p-value of a standard normal z statistic."""
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return min(1.0, max(0.0, p))


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of the chi-square distribution."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if chi2 <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, chi2 / 2.0)))


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
