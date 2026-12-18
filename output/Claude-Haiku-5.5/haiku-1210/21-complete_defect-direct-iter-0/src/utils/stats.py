import math
import statistics


def department_of(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def sample_std(values):
    values = list(values)
    return statistics.stdev(values) if len(values) > 1 else 0.0


def normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def z_test_mean(sample, population):
    """One-sample Z-test of the sample mean against the population mean.

    The population standard deviation is used as the reference sigma.
    Returns a dict with sample_mean, population_mean, sigma, z and p_value
    (two-sided).
    """
    sample = list(sample)
    population = list(population)
    if not sample:
        raise ValueError("sample must not be empty")

    sample_mean = mean(sample)
    population_mean = mean(population)
    sigma = sample_std(population)

    if sigma == 0:
        z = 0.0
    else:
        z = (sample_mean - population_mean) / (sigma / math.sqrt(len(sample)))

    p_value = 2.0 * (1.0 - normal_cdf(abs(z)))
    p_value = min(1.0, max(0.0, p_value))

    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "sigma": sigma,
        "z": z,
        "p_value": p_value,
    }
