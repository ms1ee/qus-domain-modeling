"""Statistical helpers implemented with the standard library only.

Provides a two-sided Z-test for a sample mean (known/estimated population
standard deviation, normal approximation) and a chi-squared goodness-of-fit
p-value computed through the regularized upper incomplete gamma function.
"""

import math


_EPS = 3e-12
_FPMIN = 1e-300
_MAXIT = 300


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0 or x < 0:
        raise ValueError("invalid arguments for regularized_gamma_q")
    if x == 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAXIT * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, 1.0 - p)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT * 10):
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
    return math.exp(-x + a * math.log(x) - gln) * h


def normal_two_sided_p(z):
    """Two-sided p-value of a standard normal statistic."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population_mean, population_std):
    """Two-sided Z-test of H0: sample mean equals population_mean.

    Uses the population standard deviation as sigma:
        z = (xbar - mu) / (sigma / sqrt(n))
    Returns (z, p_value), or None if the sample is empty.
    """
    sample = list(sample)
    n = len(sample)
    if n < 1:
        return None
    xbar = mean(sample)
    if population_std == 0:
        if xbar == population_mean:
            return 0.0, 1.0
        return math.copysign(math.inf, xbar - population_mean), 0.0
    z = (xbar - population_mean) / (population_std / math.sqrt(n))
    return z, normal_two_sided_p(z)


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of a chi-squared statistic. Returns None if df < 1."""
    if df < 1:
        return None
    if chi2 <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)
