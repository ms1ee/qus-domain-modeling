"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def sample_std(values):
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / (n - 1)
    return math.sqrt(variance)


def z_test_mean(sample, population):
    """Two-sided one-sample z-test of the sample mean against the population mean.

    Returns (z, p_value).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    pop_mean = mean(population)
    pop_sd = sample_std(population)
    if pop_sd == 0:
        return 0.0, 1.0
    z = (mean(sample) - pop_mean) / (pop_sd / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test. Returns (chi2_value, p_value, degrees_of_freedom)."""
    df = len(observed) - 1
    statistic = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            statistic += (obs - exp) ** 2 / exp
    if df <= 0:
        return statistic, 1.0, 0
    return statistic, chi2_survival(statistic, df), df


def chi2_survival(x, df):
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    log_term = -x + a * math.log(x) - math.lgamma(a)
    return min(1.0, max(0.0, total * math.exp(log_term)))


def _gamma_q_continued_fraction(a, x):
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
        if abs(delta - 1.0) < 1e-14:
            break
    log_term = -x + a * math.log(x) - math.lgamma(a)
    return min(1.0, max(0.0, math.exp(log_term) * h))
