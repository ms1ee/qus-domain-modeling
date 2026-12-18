"""Statistical helpers: mean, Z-test p-value and chi-square p-value."""

import math


def department_of(employee_id):
    """Department is parsed from the first 2 characters of the employee ID."""
    return str(employee_id)[:2]


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("Cannot compute mean of an empty sequence.")
    return sum(values) / len(values)


def population_std(values, mu=None):
    values = list(values)
    if not values:
        raise ValueError("Cannot compute standard deviation of an empty sequence.")
    if mu is None:
        mu = mean(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def two_sided_p_value(z):
    """Two-sided p-value for a standard normal statistic: 2 * (1 - Phi(|z|))."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi_square_p_value(x, df):
    """Survival function of the chi-square distribution: P(X >= x)."""
    if df <= 0 or x <= 0:
        return 1.0
    return _gammaincc(df / 2.0, x / 2.0)


def _gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
