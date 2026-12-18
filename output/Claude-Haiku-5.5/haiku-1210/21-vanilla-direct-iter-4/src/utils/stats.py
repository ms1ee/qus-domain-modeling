"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value.")
    return sum(values) / len(values)


def population_std(values):
    values = list(values)
    if not values:
        raise ValueError("population_std() requires at least one value.")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def two_sided_z_pvalue(z_value):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def chi_square_sf(x_value, df):
    """Survival function (p-value) of the chi-square distribution: P(X > x)."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if x_value <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, x_value / 2.0)


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return min(1.0, max(0.0, total * math.exp(log_prefactor)))


def _gamma_q_continued_fraction(a, x):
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
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return min(1.0, max(0.0, math.exp(log_prefactor) * h))
