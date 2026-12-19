"""Statistical helper functions implemented with the standard library only."""

import math

_EPSILON = 1e-12
_FPMIN = 1e-300
_MAX_ITERATIONS = 500


def mean(values):
    """Return the arithmetic mean of a non-empty iterable of numbers."""
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def population_std(values):
    """Return the population standard deviation of a non-empty iterable."""
    values = list(values)
    avg = mean(values)
    variance = sum((v - avg) ** 2 for v in values) / len(values)
    return math.sqrt(variance)


def two_sided_z_pvalue(z):
    """Return the two-sided p-value of a standard normal Z statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series representation for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITERATIONS):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPSILON:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p_value)
    # Continued fraction representation for Q(a, x) (modified Lentz)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITERATIONS + 1):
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
        if abs(delta - 1.0) < _EPSILON:
            break
    return math.exp(log_prefix) * h


def chi_square_pvalue(chi2, df):
    """Return the upper-tail p-value of a chi-square statistic with df degrees of freedom."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return min(1.0, max(0.0, _regularized_gamma_q(df / 2.0, chi2 / 2.0)))
