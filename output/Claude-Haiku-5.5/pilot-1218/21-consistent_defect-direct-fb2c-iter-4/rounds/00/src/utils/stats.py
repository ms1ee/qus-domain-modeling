"""Statistical helpers: Z-test on means and chi-square goodness-of-fit test."""

import math


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def sample_std(values):
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def z_test_mean(sample, population):
    """One-sample Z-test of the sample mean against the population mean.

    Returns (z, two-sided p-value), or None if the test is not applicable.
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or len(population) < 2:
        return None
    sigma = sample_std(population)
    if sigma == 0:
        return None
    mu = mean(population)
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p


def chi_square_test(observed, proportions):
    """Chi-square goodness-of-fit test.

    observed: observed counts per category.
    proportions: expected proportions per category (sum to 1).
    Returns (chi2, degrees of freedom, p-value), or None if not applicable.
    """
    observed = list(observed)
    proportions = list(proportions)
    total = sum(observed)
    if total == 0 or len(observed) < 2:
        return None

    chi2 = 0.0
    for obs, prop in zip(observed, proportions):
        expected = total * prop
        if expected <= 0:
            continue
        chi2 += (obs - expected) ** 2 / expected

    df = len(observed) - 1
    p = chi_square_sf(chi2, df)
    return chi2, df, p


def chi_square_sf(x, df):
    """Survival function (upper tail) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return gammaincc(df / 2.0, x / 2.0)


def gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))

    # Continued fraction (modified Lentz) for Q(a, x).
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
    q = math.exp(log_prefix) * h
    return max(0.0, min(1.0, q))
