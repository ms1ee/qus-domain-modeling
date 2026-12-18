"""Statistical helpers: Z-test for means and chi-square goodness-of-fit test."""
import math


def mean(values):
    """Arithmetic mean of a non-empty iterable of numbers."""
    values = list(values)
    if not values:
        raise ValueError("mean() of an empty sequence")
    return sum(values) / len(values)


def normal_two_sided_p_value(z):
    """Two-sided p-value of a standard normal statistic."""
    return 2.0 * (1.0 - 0.5 * (1.0 + math.erf(abs(z) / math.sqrt(2.0))))


def z_test(sample, population):
    """Z-test of the sample mean against the population mean.

    The population standard deviation is estimated from the whole population
    (sample standard deviation, n-1 denominator).

    Returns (z, p_value) or None when the test cannot be computed.
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    big_n = len(population)
    if n < 1 or big_n < 2:
        return None
    population_mean = mean(population)
    variance = sum((x - population_mean) ** 2 for x in population) / (big_n - 1)
    sd = math.sqrt(variance)
    if sd == 0:
        return None
    z = (mean(sample) - population_mean) / (sd / math.sqrt(n))
    return z, normal_two_sided_p_value(z)


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    # Continued fraction for Q(a, x) (modified Lentz method)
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
        if abs(delta - 1.0) < 1e-14:
            break
    return min(1.0, math.exp(log_prefix) * h)


def chi_square_survival(chi2, df):
    """P(X >= chi2) for a chi-square distribution with df degrees of freedom."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if chi2 <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi2, degrees_of_freedom, p_value) or None when fewer than two
    categories have a positive expected count.
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    if len(pairs) < 2:
        return None
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    return chi2, df, chi_square_survival(chi2, df)
