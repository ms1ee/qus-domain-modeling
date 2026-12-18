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
