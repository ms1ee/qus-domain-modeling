"""Statistical helpers: Z-test for means and chi-square goodness-of-fit test."""
import math


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("cannot compute the mean of an empty sequence")
    return sum(values) / len(values)


def population_std(values, mu=None):
    values = list(values)
    if not values:
        raise ValueError("cannot compute the standard deviation of an empty sequence")
    mu = mean(values) if mu is None else mu
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def z_test(sample, population):
    """Two-sided Z-test of the sample mean against the population mean.

    Returns (z statistic, two-sided p-value).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0:
        raise ValueError("sample must not be empty")
    mu = mean(population)
    sigma = population_std(population, mu)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi2 statistic, degrees of freedom, p-value).
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    df = len(pairs) - 1
    if df <= 0:
        return 0.0, 0, 1.0
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    p = chi_square_survival(chi2, df)
    return chi2, df, p


def chi_square_survival(x, df):
    """P(X >= x) for chi-square distribution with df degrees of freedom."""
    return regularized_upper_gamma(df / 2.0, x / 2.0)


def regularized_upper_gamma(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
