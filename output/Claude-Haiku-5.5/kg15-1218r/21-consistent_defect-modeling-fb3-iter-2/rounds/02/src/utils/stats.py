"""Statistical helpers: Z-test, chi-square test and p-value computation (standard library only)."""

import math


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("mean of empty sequence")
    return sum(values) / len(values)


def population_std(values, avg=None):
    values = list(values)
    if not values:
        return 0.0
    if avg is None:
        avg = mean(values)
    return math.sqrt(sum((value - avg) ** 2 for value in values) / len(values))


def z_test_mean(sample_values, population_values):
    """
    One-sample Z-test of the sample mean against the population mean.
    The population standard deviation is taken from the population.
    Returns (sample_mean, population_mean, z, two_sided_p_value).
    """
    population_values = list(population_values)
    sample_values = list(sample_values)
    pop_mean = mean(population_values)
    sigma = population_std(population_values, pop_mean)
    n = len(sample_values)
    if n == 0:
        return pop_mean, pop_mean, 0.0, 1.0
    sample_mean = mean(sample_values)
    if sigma == 0:
        return sample_mean, pop_mean, 0.0, 1.0
    z = (sample_mean - pop_mean) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return sample_mean, pop_mean, z, min(1.0, max(0.0, p_value))


def chi_square_test(observed, expected):
    """
    Pearson chi-square statistic. Cells with expected <= 0 are ignored.
    Returns (chi_square_value, degrees_of_freedom).
    """
    chi2 = 0.0
    cells = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        chi2 += (obs - exp) ** 2 / exp
        cells += 1
    df = max(cells - 1, 0)
    return chi2, df


def chi_square_sf(x, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if df <= 0 or x <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, x / 2.0)


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        return 1.0
    if x == 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series representation for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefactor)
        return min(1.0, max(0.0, 1.0 - p))

    # Continued fraction for Q(a, x) (modified Lentz's method)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
    q = math.exp(log_prefactor) * h
    return min(1.0, max(0.0, q))
