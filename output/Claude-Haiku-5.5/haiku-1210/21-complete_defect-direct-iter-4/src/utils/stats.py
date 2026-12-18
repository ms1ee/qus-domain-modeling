"""Basic statistics helpers (standard library only)."""
import math


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def population_stdev(values):
    values = list(values)
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def two_sided_p_value(z_value):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """One-sample Z-test of the sample mean against the population mean.

    Uses the population standard deviation of `population`.
    Returns (z_statistic, two_sided_p_value).
    """
    sample = list(sample)
    population = list(population)
    if not sample:
        raise ValueError("z_test_mean() requires a non-empty sample")
    population_mean = mean(population)
    sigma = population_stdev(population)
    if sigma == 0:
        # All population values are identical; the sample mean equals the population mean.
        return 0.0, 1.0
    z_value = (mean(sample) - population_mean) / (sigma / math.sqrt(len(sample)))
    return z_value, two_sided_p_value(z_value)
