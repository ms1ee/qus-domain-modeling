"""Statistical helpers: mean, sample standard deviation and Z-test."""
import math


def normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def mean(values):
    return sum(values) / len(values) if values else 0.0


def sample_std(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def z_test_mean(sample, population):
    """Two-sided Z-test of the sample mean against the population mean.

    The population standard deviation is estimated from the population itself.
    Returns (z_score, p_value).
    """
    n = len(sample)
    if n == 0:
        raise ValueError("sample must not be empty")
    sd = sample_std(population)
    mu = mean(population)
    if sd == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sd / math.sqrt(n))
    p = 2.0 * (1.0 - normal_cdf(abs(z)))
    return z, min(max(p, 0.0), 1.0)
