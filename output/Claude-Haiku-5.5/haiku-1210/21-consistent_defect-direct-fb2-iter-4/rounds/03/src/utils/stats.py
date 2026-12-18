"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    values = list(values)
    if not values:
        raise ValueError("Cannot compute the mean of an empty sequence.")
    return sum(values) / len(values)


def sample_std(values):
    """Return the sample standard deviation (n - 1 denominator)."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / (n - 1)
    return math.sqrt(variance)


def z_test_two_tailed_p(z):
    """Two-tailed p-value for a standard normal test statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if x <= 0:
        return 1.0
    return _gamma_upper_regularized(df / 2.0, x / 2.0)


def _gamma_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_lower_series(a, x)
    return _gamma_upper_continued_fraction(a, x)


def _gamma_lower_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    log_value = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_value)


def _gamma_upper_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via Lentz's continued fraction."""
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
        if abs(delta - 1.0) < 1e-15:
            break
    log_value = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_value) * h
