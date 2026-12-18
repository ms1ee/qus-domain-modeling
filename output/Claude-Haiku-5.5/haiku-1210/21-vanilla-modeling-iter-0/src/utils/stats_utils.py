"""Statistical helpers used by the fairness report (standard library only)."""

import math


def mean(values):
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values):
    values = list(values)
    if not values:
        return 0.0
    mu = mean(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def z_test_mean(sample, population):
    """
    Two-sided one-sample Z-test of the sample mean against the population mean.
    The population standard deviation is treated as known.
    Returns (z statistic, two-sided p-value).
    """
    sample = list(sample)
    population = list(population)
    if not sample or not population:
        return 0.0, 1.0
    mu = mean(population)
    sigma = population_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(len(sample)))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, min(1.0, p_value)


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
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


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) by continued fraction."""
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


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_p_series(a, x))
    return min(1.0, _gamma_q_continued_fraction(a, x))


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def chi_square_test(observed, expected):
    """
    Pearson chi-square goodness-of-fit statistic.
    Returns (chi2 value, p-value, degrees of freedom).
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    df = len(pairs) - 1
    if df <= 0:
        return 0.0, 1.0, max(df, 0)
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    return chi2, chi_square_sf(chi2, df), df
