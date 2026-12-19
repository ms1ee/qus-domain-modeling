"""Statistical helpers: mean, standard deviations, Z-test and chi-squared test."""
import math


def normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def mean(values):
    return sum(values) / len(values) if values else 0.0


def population_std(values):
    n = len(values)
    if n == 0:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / n)


def z_test_mean(sample, population):
    """Two-sided Z-test of the sample mean against the population mean.

    The population is the full employee list, so its standard deviation
    (population form, ddof=0) is used as sigma.
    Returns (z_score, p_value).
    """
    n = len(sample)
    if n == 0:
        raise ValueError("sample must not be empty")
    sigma = population_std(population)
    mu = mean(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p = 2.0 * (1.0 - normal_cdf(abs(z)))
    return z, min(max(p, 0.0), 1.0)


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
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_p_series(a, x)))
    return max(0.0, min(1.0, _gamma_q_continued_fraction(a, x)))


def chi_square_test(observed, expected):
    """Chi-squared goodness-of-fit test.

    observed, expected: sequences of equal length (expected counts > 0).
    Returns (chi2_statistic, p_value) with df = len(observed) - 1.
    """
    if len(observed) != len(expected):
        raise ValueError("observed and expected must have the same length")
    statistic = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        statistic += (o - e) ** 2 / e
    df = len(observed) - 1
    if df <= 0:
        return statistic, 1.0
    p = regularized_gamma_q(df / 2.0, statistic / 2.0)
    return statistic, p
