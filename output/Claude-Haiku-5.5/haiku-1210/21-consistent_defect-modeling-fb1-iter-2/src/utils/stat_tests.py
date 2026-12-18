"""Statistical helper functions used by the fairness report.

Implements the sample mean Z-test (normal approximation, two-sided p-value)
and the chi-square goodness-of-fit test, using only the standard library.
"""

import math

_EPS = 1e-12
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def pstdev(values):
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def sample_stdev(values):
    """Sample standard deviation (n-1 denominator); returns 0.0 if fewer than 2 values."""
    values = list(values)
    if len(values) < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def z_test_mean(sample, population):
    """Z-test of the sample mean against the population mean.

    The population standard deviation is estimated from the sample of all
    population values (n-1 denominator). Returns (z statistic, two-sided
    p-value). If the spread is zero or the sample is empty, z is 0.0 and p is 1.0.
    """
    sample = list(sample)
    population = list(population)
    if not sample or not population:
        return 0.0, 1.0
    mu = mean(population)
    sigma = sample_stdev(population)
    if sigma <= 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(len(sample)))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, min(max(p_value, 0.0), 1.0)


def chi_square_statistic(observed, expected):
    """Return (chi-square statistic, degrees of freedom).

    Categories with an expected count of zero are ignored.
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    chi2 = 0.0
    for o, e in pairs:
        chi2 += (o - e) ** 2 / e
    df = max(len(pairs) - 1, 0)
    return chi2, df


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of the chi-square distribution."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return min(max(_regularized_gamma_q(df / 2.0, chi2 / 2.0), 0.0), 1.0)


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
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
    """Regularized upper incomplete gamma Q(a, x) via Lentz's continued fraction."""
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER):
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
