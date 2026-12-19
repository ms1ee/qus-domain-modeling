"""Statistical helpers (standard library only): Z-test and chi-square test."""

import math
import statistics

SIGNIFICANCE_LEVEL = 0.05


def two_sided_p_value_from_z(z):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample_values, population_values):
    """One-sample Z-test of the sample mean against the population mean.

    Returns (z, p_value) or None when the test cannot be computed.
    """
    n = len(sample_values)
    if n == 0 or len(population_values) < 2:
        return None
    pop_mean = statistics.fmean(population_values)
    pop_sd = statistics.stdev(population_values)
    if pop_sd == 0:
        return None
    z = (statistics.fmean(sample_values) - pop_mean) / (pop_sd / math.sqrt(n))
    return z, two_sided_p_value_from_z(z)


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square statistic over categories with positive expected counts.

    Returns (chi2, df, p_value). If there is only one category, df is 0 and p is 1.0.
    """
    stat = 0.0
    categories = 0
    for category, exp in expected.items():
        if exp <= 0:
            continue
        categories += 1
        obs = observed.get(category, 0)
        stat += (obs - exp) ** 2 / exp
    df = categories - 1
    if df <= 0:
        return stat, 0, 1.0
    p_value = regularized_gamma_q(df / 2.0, stat / 2.0)
    return stat, df, p_value


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction (modified Lentz) for Q(a, x)
    b = x + 1.0 - a
    c = 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return min(1.0, math.exp(log_prefix) * h)
