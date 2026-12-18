"""Statistical helper functions used for fairness verification."""

import math


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    avg = mean(values)
    variance = sum((value - avg) ** 2 for value in values) / len(values)
    return math.sqrt(variance)


def normal_cdf(x):
    """Cumulative distribution function of the standard normal distribution."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def z_test_mean(sample, population):
    """One-sample Z-test of the sample mean against the population mean.

    The population standard deviation is used as the known sigma.
    Returns a tuple (z_score, two_sided_p_value).
    If the test cannot be computed (empty sample or zero deviation),
    returns (0.0, 1.0).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return 0.0, 1.0
    population_mean = mean(population)
    sigma = population_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z_score = (mean(sample) - population_mean) / (sigma / math.sqrt(n))
    p_value = 2.0 * (1.0 - normal_cdf(abs(z_score)))
    p_value = min(1.0, max(0.0, p_value))
    return z_score, p_value


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) by continued fraction (Lentz)."""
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_sf(statistic, df):
    """Survival function (upper tail p-value) of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    if statistic <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, statistic / 2.0)))


def chi_square_test(observed, expected_proportions):
    """Chi-squared goodness-of-fit test.

    observed: list of observed counts per category.
    expected_proportions: list of expected probabilities per category (same length).
    Returns (chi_square_statistic, degrees_of_freedom, p_value).
    If the test cannot be computed, returns (0.0, 0, 1.0).
    """
    observed = list(observed)
    total = sum(observed)
    pairs = [
        (count, proportion)
        for count, proportion in zip(observed, expected_proportions)
        if proportion > 0
    ]
    if total == 0 or len(pairs) < 2:
        return 0.0, 0, 1.0

    statistic = 0.0
    for count, proportion in pairs:
        expected = total * proportion
        statistic += (count - expected) ** 2 / expected
    df = len(pairs) - 1
    return statistic, df, chi_square_sf(statistic, df)
