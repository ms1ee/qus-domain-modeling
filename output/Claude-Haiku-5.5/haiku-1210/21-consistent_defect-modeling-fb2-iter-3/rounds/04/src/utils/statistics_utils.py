"""Statistical helpers: Z-test, chi-square test and supporting distributions."""

import math


def mean(values) -> float:
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_std_dev(values) -> float:
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_tailed_p_value(z: float) -> float:
    """Two-tailed p-value of a standard normal Z statistic."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """
    One-sample Z-test of the sample mean against the population mean.
    Uses the population standard deviation of the full population.
    Returns (z_score, two_tailed_p_value).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return 0.0, 1.0
    mu = mean(population)
    sigma = population_std_dev(population)
    sample_mean = mean(sample)
    if sigma == 0:
        if sample_mean == mu:
            return 0.0, 1.0
        return float("inf"), 0.0
    z = (sample_mean - mu) / (sigma / math.sqrt(n))
    return z, normal_two_tailed_p_value(z)


def _gamma_p_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_survival(chi2: float, df: int) -> float:
    """Upper-tail p-value of the chi-square distribution."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_test(observed, expected):
    """
    Pearson chi-square goodness-of-fit test.
    Categories with expected count <= 0 are ignored.
    Returns (chi_square_value, degrees_of_freedom, p_value).
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = max(len(pairs) - 1, 0)
    p_value = chi_square_survival(chi2, df)
    return chi2, df, p_value
