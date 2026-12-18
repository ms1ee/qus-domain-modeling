"""Statistical helpers: Z-test for means and chi-square goodness-of-fit test."""

import math


def mean(values):
    if not values:
        raise ValueError("Cannot compute the mean of an empty sequence.")
    return sum(values) / len(values)


def pstdev(values):
    """Population standard deviation."""
    if not values:
        raise ValueError("Cannot compute the standard deviation of an empty sequence.")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """Z-test comparing a sample mean with a population mean (population sd known).

    Returns (z, p_value).
    """
    n = len(sample)
    if n == 0:
        raise ValueError("Sample must not be empty.")
    population_mean = mean(population)
    population_sd = pstdev(population)
    sample_mean = mean(sample)
    if population_sd == 0:
        z = 0.0 if sample_mean == population_mean else math.inf
    else:
        z = (sample_mean - population_mean) / (population_sd / math.sqrt(n))
    return z, normal_two_sided_p(z)


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit statistic.

    Returns (chi2, degrees_of_freedom, p_value).
    """
    if len(observed) != len(expected):
        raise ValueError("Observed and expected lengths differ.")
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    if df <= 0:
        return 0.0, 0, 1.0
    return chi2, df, chi2_sf(chi2, df)


def chi2_sf(x, df):
    """Survival function (upper tail probability) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if x <= 0:
        return 1.0
    a = df / 2.0
    half_x = x / 2.0
    if half_x < a + 1.0:
        return 1.0 - _gamma_p_series(a, half_x)
    return _gamma_q_continued_fraction(a, half_x)


def _log_prefactor(a, x):
    return -x + a * math.log(x) - math.lgamma(a)


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(_log_prefactor(a, x))


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via Lentz's continued fraction."""
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(_log_prefactor(a, x)) * h
