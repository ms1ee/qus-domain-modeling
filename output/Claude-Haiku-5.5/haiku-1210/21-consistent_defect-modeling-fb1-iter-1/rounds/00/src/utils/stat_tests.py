"""Statistical tests implemented with the standard library only."""

import math


def z_test_mean(sample_mean, population_mean, population_std, sample_size):
    """Two-sided one-sample Z-test of a sample mean against a population mean.

    Returns (z_score, p_value).
    """
    if sample_size <= 0 or population_std <= 0:
        return 0.0, 1.0
    z = (sample_mean - population_mean) / (population_std / math.sqrt(sample_size))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value


def chi_square_test(observed, expected):
    """Pearson chi-square goodness-of-fit test.

    Returns (chi_square, degrees_of_freedom, p_value).
    """
    chi2 = 0.0
    used = 0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
            used += 1
    df = used - 1
    if df <= 0:
        return 0.0, 0, 1.0
    return chi2, df, chi_square_sf(chi2, df)


def chi_square_sf(x, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x, log_prefix)
    return _gamma_q_continued_fraction(a, x, log_prefix)


def _gamma_p_series(a, x, log_prefix):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(log_prefix)


def _gamma_q_continued_fraction(a, x, log_prefix):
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(log_prefix) * h
