"""Statistical helpers: Z-test, chi-square goodness-of-fit and p-values (standard library only)."""

import math
import statistics as pystats


def normal_two_sided_p_value(z_score):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z_score) / math.sqrt(2.0))


def _gammainc_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("shape parameter must be positive")
    if x <= 0:
        return 1.0
    log_gamma = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for the lower regularized function P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p_value = total * math.exp(-x + a * math.log(x) - log_gamma)
        return max(0.0, 1.0 - p_value)
    # Continued fraction (modified Lentz) for Q(a, x)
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - log_gamma) * h


def chi_square_p_value(chi_square, degrees_of_freedom):
    """Upper-tail p-value of the chi-square distribution."""
    if degrees_of_freedom <= 0 or chi_square <= 0:
        return 1.0
    return _gammainc_upper_regularized(degrees_of_freedom / 2.0, chi_square / 2.0)


def z_test_sample_mean(sample, population):
    """Z-test comparing the sample mean with the population mean.

    Returns (z_score, two_sided_p_value). The population standard deviation is used.
    """
    if not sample or not population:
        raise ValueError("sample and population must not be empty")
    population_mean = pystats.fmean(population)
    population_std = pystats.pstdev(population)
    sample_mean = pystats.fmean(sample)
    n = len(sample)
    if population_std == 0:
        z_score = 0.0
    else:
        z_score = (sample_mean - population_mean) / (population_std / math.sqrt(n))
    return z_score, normal_two_sided_p_value(z_score)


def chi_square_goodness_of_fit(observed, proportions):
    """Chi-square goodness-of-fit test.

    observed: list of observed counts per category.
    proportions: expected proportions per category (sum to 1).
    Returns (chi_square_value, degrees_of_freedom, p_value).
    """
    total = sum(observed)
    if total <= 0:
        raise ValueError("total observed count must be positive")
    chi_square = 0.0
    categories = 0
    for obs, prop in zip(observed, proportions):
        expected = total * prop
        if expected > 0:
            chi_square += (obs - expected) ** 2 / expected
            categories += 1
    degrees_of_freedom = categories - 1
    if degrees_of_freedom < 1:
        return chi_square, 0, 1.0
    return chi_square, degrees_of_freedom, chi_square_p_value(chi_square, degrees_of_freedom)
