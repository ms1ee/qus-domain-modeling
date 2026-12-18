"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test_mean(sample_mean, population_mean, population_std_dev, n):
    """Two-sided one-sample Z-test for a mean with known population standard deviation.

    Returns (z statistic, two-sided p-value).
    """
    if n <= 0 or population_std_dev <= 0:
        return 0.0, 1.0
    z = (sample_mean - population_mean) / (population_std_dev / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value


def chi_square_sf(x, df):
    """Survival function (right-tail p-value) of the chi-square distribution."""
    if df <= 0 or x <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, x / 2.0)


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    log_factor = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_factor)


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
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
    log_factor = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_factor) * h
