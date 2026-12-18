"""Statistical helper functions implemented with the standard library."""

import math


def mean(values):
    """Return the arithmetic mean of a sequence of numbers."""
    values = list(values)
    if not values:
        raise ValueError("Cannot compute the mean of an empty sequence.")
    return sum(values) / len(values)


def sample_stdev(values):
    """Return the sample standard deviation (n - 1 denominator)."""
    values = list(values)
    count = len(values)
    if count < 2:
        return 0.0
    avg = mean(values)
    variance = sum((value - avg) ** 2 for value in values) / (count - 1)
    return math.sqrt(variance)


def two_sided_p_value(z_value):
    """Return the two-sided p-value for a standard normal z statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """One-sample Z-test comparing a sample mean with the population mean.

    Returns a tuple (z_statistic, two_sided_p_value).
    """
    sample = list(sample)
    population = list(population)
    if not sample or not population:
        raise ValueError("Z-test requires non-empty sample and population.")

    population_mean = mean(population)
    population_sd = sample_stdev(population)
    difference = mean(sample) - population_mean

    if population_sd == 0:
        # No variability in the population: the test is degenerate.
        return 0.0, 1.0

    standard_error = population_sd / math.sqrt(len(sample))
    z_value = difference / standard_error
    return z_value, two_sided_p_value(z_value)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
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


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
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
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def chi_squared_sf(statistic, df):
    """Survival function (right-tail p-value) of the chi-squared distribution."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if statistic <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, statistic / 2.0)))


def chi_squared_goodness_of_fit(observed, expected_proportions):
    """Chi-squared goodness-of-fit test.

    observed: list of observed counts.
    expected_proportions: list of expected probabilities (same length, sum to 1).
    Returns a tuple (chi_squared_statistic, p_value, degrees_of_freedom).
    """
    observed = list(observed)
    expected_proportions = list(expected_proportions)
    if len(observed) != len(expected_proportions):
        raise ValueError("Observed and expected lengths differ.")
    total = sum(observed)
    categories = len(observed)
    if total == 0 or categories < 2:
        return 0.0, 1.0, max(categories - 1, 0)

    statistic = 0.0
    for obs, proportion in zip(observed, expected_proportions):
        expected = total * proportion
        if expected <= 0:
            continue
        statistic += (obs - expected) ** 2 / expected

    df = categories - 1
    return statistic, chi_squared_sf(statistic, df), df
