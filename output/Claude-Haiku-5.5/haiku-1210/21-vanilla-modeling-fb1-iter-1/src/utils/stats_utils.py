"""Statistical helpers: mean, standard deviation, Z-test and chi-square test."""

import math


_EPS = 1e-12
_FPMIN = 1e-300
_MAX_ITER = 1000


def mean(values):
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values):
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test_mean(sample, population):
    """
    Two-sided Z-test comparing the sample mean with the population mean.
    The population standard deviation is treated as known.
    Returns (z statistic, two-sided p-value).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return 0.0, 1.0
    pop_mean = mean(population)
    pop_std = population_std(population)
    if pop_std == 0:
        return 0.0, 1.0
    z = (mean(sample) - pop_mean) / (pop_std / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return z, min(max(p_value, 0.0), 1.0)


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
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
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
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
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        q = 1.0 - _gamma_p_series(a, x)
    else:
        q = _gamma_q_continued_fraction(a, x)
    return min(max(q, 0.0), 1.0)


def chi_square_test(observed, expected):
    """
    Chi-square goodness-of-fit test.
    Returns (chi-square statistic, p-value). Categories with zero expected count are ignored.
    """
    stat = 0.0
    valid_categories = 0
    for o, e in zip(observed, expected):
        if e > 0:
            stat += (o - e) ** 2 / e
            valid_categories += 1
    df = valid_categories - 1
    if df <= 0:
        return stat, 1.0
    p_value = regularized_gamma_q(df / 2.0, stat / 2.0)
    return stat, p_value
