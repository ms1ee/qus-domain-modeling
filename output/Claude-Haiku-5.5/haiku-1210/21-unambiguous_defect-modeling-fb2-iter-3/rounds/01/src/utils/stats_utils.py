"""Statistical helpers implemented with the standard library only.

Provides a two-sided one-sample Z-test (normal approximation) and a
chi-squared goodness-of-fit test. P-values are computed exactly from the
normal distribution (via erfc) and the regularized upper incomplete gamma
function (chi-squared distribution).
"""

import math

_EPSILON = 3.0e-14
_TINY = 1.0e-300
_MAX_ITERATIONS = 300


def mean(values):
    if not values:
        raise ValueError("mean of an empty sequence is undefined")
    return sum(values) / len(values)


def sample_std(values):
    """Sample standard deviation (n - 1 denominator)."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def population_std(values):
    """Population standard deviation (n denominator)."""
    if not values:
        raise ValueError("population_std of an empty sequence is undefined")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test_one_sample(sample, mu, sigma):
    """Two-sided one-sample Z-test with known (population) standard deviation.

    Returns (z statistic, two-sided p-value).
    """
    n = len(sample)
    if n < 1:
        raise ValueError("Z-test requires at least 1 observation")
    m = mean(sample)
    if sigma <= 0.0:
        if m == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, m - mu), 0.0
    z_stat = (m - mu) / (sigma / math.sqrt(n))
    # Two-sided p-value: 2 * (1 - Phi(|z|)) = erfc(|z| / sqrt(2))
    p_value = math.erfc(abs(z_stat) / math.sqrt(2.0))
    return z_stat, min(1.0, max(0.0, p_value))


# ----------------------------------------------------------------------
# Incomplete gamma (for chi-squared distribution)
# ----------------------------------------------------------------------
def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITERATIONS):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPSILON:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) by continued fraction."""
    b = x + 1.0 - a
    c = 1.0 / _TINY
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITERATIONS + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _TINY:
            d = _TINY
        c = b + an / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPSILON:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, max(0.0, _gamma_continued_fraction(a, x)))


def chi_squared_goodness_of_fit(observed, expected):
    """Chi-squared goodness-of-fit. Returns (chi2 statistic, degrees of freedom, p-value)."""
    k = len(observed)
    if k < 2:
        return 0.0, 0, 1.0
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = k - 1
    p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p_value


# Backward-compatible alias.
chi_square_goodness_of_fit = chi_squared_goodness_of_fit
