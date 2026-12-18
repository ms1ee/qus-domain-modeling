"""Statistical helpers: Z-test for means and chi-square test."""

import math
import statistics


def _regularized_upper_gamma(a: float, x: float) -> float:
    """Return the regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for the lower regularized gamma P(a, x)
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))
    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_sf(x: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0 or x <= 0:
        return 1.0
    return _regularized_upper_gamma(df / 2.0, x / 2.0)


def chi_square_test(observed: list, expected: list) -> tuple:
    """Return (chi2 statistic, p-value, degrees of freedom).

    Categories with an expected count of zero are ignored.
    """
    chi2 = 0.0
    categories = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        chi2 += (obs - exp) ** 2 / exp
        categories += 1
    df = categories - 1
    if df < 1:
        return 0.0, 1.0, 0
    return chi2, chi_square_sf(chi2, df), df


def z_test_mean(sample: list, population: list) -> tuple:
    """Two-sided Z-test of the sample mean against the population mean.

    Returns (z statistic, two-sided p-value).
    """
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    mu = statistics.fmean(population)
    sigma = statistics.pstdev(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (statistics.fmean(sample) - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value
