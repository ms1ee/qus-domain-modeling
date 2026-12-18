"""Statistical helpers: Z-test for means and chi-square goodness-of-fit test."""
import math
import statistics


def z_test_sample_mean(sample, population):
    """Two-sided Z-test comparing the sample mean with the population mean.

    Uses the population standard deviation (sample standard deviation of the
    full population) as the known sigma.

    Returns (z, p_value, sample_mean, population_mean).
    """
    if not sample or not population:
        return 0.0, 1.0, 0.0, 0.0

    n = len(sample)
    sample_mean = statistics.fmean(sample)
    population_mean = statistics.fmean(population)
    sigma = statistics.stdev(population) if len(population) > 1 else 0.0

    if sigma == 0:
        diff = sample_mean - population_mean
        if diff == 0:
            return 0.0, 1.0, sample_mean, population_mean
        return math.copysign(math.inf, diff), 0.0, sample_mean, population_mean

    z = (sample_mean - population_mean) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return z, p_value, sample_mean, population_mean


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi2, p_value, degrees_of_freedom). If there is only one category,
    the test is not applicable and p_value is 1.0.
    """
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
    df = len(observed) - 1
    if df <= 0:
        return chi2, 1.0, 0
    return chi2, chi_square_survival(chi2, df), df


def chi_square_survival(x, df):
    """Survival function (upper tail probability) of the chi-square distribution."""
    if x <= 0:
        return 1.0
    return gammaincc(df / 2.0, x / 2.0)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    term = 1.0 / a
    total = term
    ap = a
    for _ in range(1000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, _gamma_continued_fraction(a, x))
