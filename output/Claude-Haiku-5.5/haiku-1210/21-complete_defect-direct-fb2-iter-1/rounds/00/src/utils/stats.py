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
