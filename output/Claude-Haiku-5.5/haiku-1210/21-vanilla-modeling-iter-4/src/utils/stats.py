"""Statistical helper functions implemented with the standard library only."""

import math

_EPS = 3.0e-16
_FPMIN = 1.0e-300
_ITMAX = 300


def mean(values):
    """Return the arithmetic mean of an iterable (0.0 for an empty iterable)."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def sample_stdev(values):
    """Return the sample standard deviation (n - 1 denominator)."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)


def normal_two_sided_p(z):
    """Two-sided p-value for a standard normal test statistic z."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_ITMAX):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) by continued fraction (Lentz)."""
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _ITMAX + 1):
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
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_sf(statistic, degrees_of_freedom):
    """Survival function (p-value) of the chi-square distribution."""
    if degrees_of_freedom <= 0 or statistic <= 0:
        return 1.0
    return regularized_gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)
