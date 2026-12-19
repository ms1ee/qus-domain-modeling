"""Statistical helper functions used by the fairness report."""

import math


def mean(values):
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_stdev(values):
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def two_sided_p_value(z):
    """Two-sided p-value for a standard normal test statistic."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))
