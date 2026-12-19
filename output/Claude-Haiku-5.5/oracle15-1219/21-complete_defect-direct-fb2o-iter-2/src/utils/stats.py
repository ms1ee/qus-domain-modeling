"""Statistical helper functions (standard library only)."""

import math


def mean(values) -> float:
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def population_std(values) -> float:
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((v - avg) ** 2 for v in values) / len(values))


def two_sided_p_value(z: float) -> float:
    """Two-sided p-value of a standard normal statistic: 2 * (1 - Phi(|z|))."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """One-sample Z-test of the sample mean against the population mean.

    The population standard deviation is used as sigma.
    Returns (z, p_value) or None if the test is not applicable
    (empty sample, empty population, or zero population deviation).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return None
    sigma = population_std(population)
    if sigma == 0:
        return None
    mu = mean(population)
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    return z, two_sided_p_value(z)


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
    eps = 1e-14
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * eps:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
    eps = 1e-14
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
        if abs(delta - 1.0) < eps:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi_square_survival(statistic: float, degrees_of_freedom: int) -> float:
    """P(X >= statistic) for a chi-squared distribution with the given degrees of freedom."""
    if degrees_of_freedom < 1:
        raise ValueError("degrees_of_freedom must be at least 1")
    if statistic <= 0:
        return 1.0
    a = degrees_of_freedom / 2.0
    x = statistic / 2.0
    if x < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_series(a, x)))
    return max(0.0, min(1.0, _gamma_continued_fraction(a, x)))


def chi_square_goodness_of_fit(observed, expected_probabilities):
    """Chi-squared goodness-of-fit test.

    observed: list of observed counts.
    expected_probabilities: list of expected category probabilities (same length, sum ~1).
    Returns (statistic, degrees_of_freedom, p_value) or None if not applicable.
    Categories with zero expected count are ignored.
    """
    observed = list(observed)
    probs = list(expected_probabilities)
    total = sum(observed)
    if total <= 0 or len(observed) != len(probs):
        return None
    statistic = 0.0
    categories = 0
    for count, prob in zip(observed, probs):
        expected = total * prob
        if expected <= 0:
            continue
        statistic += (count - expected) ** 2 / expected
        categories += 1
    dof = categories - 1
    if dof < 1:
        return None
    return statistic, dof, chi_square_survival(statistic, dof)
