import math


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation; returns 0.0 for an empty sequence."""
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test_mean(sample, population):
    """
    Two-sided Z-test comparing the sample mean against the population mean.
    The population standard deviation is taken from the population.
    Returns (z_score, p_value).
    """
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    mu = mean(population)
    sigma = population_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return z, min(max(p_value, 0.0), 1.0)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_prefactor)


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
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
        if abs(delta - 1.0) < 1e-14:
            break
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_prefactor) * h


def regularized_gamma_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, max(0.0, _gamma_continued_fraction(a, x)))


def chi_square_p_value(chi_square_value, degrees_of_freedom):
    """Upper-tail p-value of the chi-square distribution."""
    if degrees_of_freedom <= 0 or chi_square_value <= 0:
        return 1.0
    return regularized_gamma_upper(degrees_of_freedom / 2.0, chi_square_value / 2.0)


def chi_square_goodness_of_fit(observed, expected):
    """
    Chi-square goodness-of-fit test.
    Categories with non-positive expected counts are skipped.
    Returns (chi_square_value, degrees_of_freedom, p_value).
    """
    chi_square = 0.0
    categories = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        chi_square += (obs - exp) ** 2 / exp
        categories += 1
    degrees_of_freedom = max(categories - 1, 0)
    p_value = chi_square_p_value(chi_square, degrees_of_freedom)
    return chi_square, degrees_of_freedom, p_value
