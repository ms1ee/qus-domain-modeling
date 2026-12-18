"""Statistical helpers: mean and two-sided Z-test."""

import math
import statistics


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    return statistics.fmean(values)


def z_test_mean(sample, population):
    """Z-test of the sample mean against the population mean.

    Uses the population standard deviation as the known sigma.
    Returns (sample_mean, population_mean, sigma, z, two_sided_p_value).
    """
    if not sample:
        raise ValueError("Sample must not be empty.")
    if not population:
        raise ValueError("Population must not be empty.")
    n = len(sample)
    sample_mean = statistics.fmean(sample)
    population_mean = statistics.fmean(population)
    sigma = statistics.pstdev(population)
    if sigma == 0:
        z_value = 0.0
    else:
        standard_error = sigma / math.sqrt(n)
        z_value = (sample_mean - population_mean) / standard_error
    p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
    return sample_mean, population_mean, sigma, z_value, p_value
