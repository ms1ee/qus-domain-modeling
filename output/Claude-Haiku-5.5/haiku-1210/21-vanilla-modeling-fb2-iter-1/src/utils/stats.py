"""Statistical helper functions implemented with the standard library only."""

import math


def mean(values):
    """Return the arithmetic mean of a non-empty sequence of numbers."""
    if not values:
        raise ValueError("Cannot compute the mean of an empty sequence.")
    return sum(values) / len(values)


def sample_std(values):
    """Return the sample standard deviation (n - 1 denominator)."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def z_test(sample_values, population_values):
    """
    One-sample Z-test comparing the mean of sample_values with the mean of
    population_values. Returns (z, two-sided p-value).
    """
    if not sample_values:
        return 0.0, 1.0
    population_mean = mean(population_values)
    population_sigma = sample_std(population_values)
    sample_mean = mean(sample_values)
    n = len(sample_values)

    if population_sigma == 0:
        if sample_mean == population_mean:
            return 0.0, 1.0
        return math.inf, 0.0

    z = (sample_mean - population_mean) / (population_sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value


def chi_square_test(observed, expected):
    """
    Pearson chi-square goodness-of-fit test.
    Returns (chi2 statistic, p-value, degrees of freedom).
    """
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    if df < 1:
        return chi2, 1.0, 0
    return chi2, chi_square_sf(chi2, df), df


def chi_square_sf(x, df):
    """Survival function (upper tail probability) of the chi-square distribution."""
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("Parameter a must be positive.")
    if x < 0:
        raise ValueError("Parameter x must be non-negative.")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_prefactor)


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) by continued fraction (Lentz)."""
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
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_prefactor) * h
