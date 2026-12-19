"""Statistical helper functions (standard library only)."""

import math


def mean(values) -> float:
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values) -> float:
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((v - avg) ** 2 for v in values) / len(values))


def two_sided_p_value(z: float) -> float:
    """Two-sided p-value of a standard normal statistic: 2 * (1 - Phi(|z|))."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """One-sample Z-test of the sample mean against the population mean.

    The population standard deviation is used as sigma.
    Returns (z, p_value) or None if the test is not applicable
    (empty sample, empty population, or zero population deviation).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return None
    sigma = population_std(population)
    if sigma == 0:
        return None
    mu = mean(population)
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    return z, two_sided_p_value(z)
