"""Statistical helpers implemented with the standard library only."""

import math


def mean(values) -> float:
    """Arithmetic mean of a non-empty iterable."""
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def population_std(values) -> float:
    """Population standard deviation of a non-empty iterable."""
    values = list(values)
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def two_sided_p_from_z(z: float) -> float:
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population_mean: float, population_standard_deviation: float):
    """
    One-sample Z-test of the sample mean against a known population mean.

    Returns (z, two-sided p-value), or None if the test is not applicable.
    """
    sample = list(sample)
    if not sample or population_standard_deviation <= 0:
        return None
    standard_error = population_standard_deviation / math.sqrt(len(sample))
    z = (mean(sample) - population_mean) / standard_error
    return z, two_sided_p_from_z(z)


def _regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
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
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, 1.0 - p)

    # Continued fraction (modified Lentz) for Q(a, x)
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(log_prefactor) * h


def chi_square_sf(x: float, df: int) -> float:
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if df < 1:
        raise ValueError("degrees of freedom must be at least 1")
    if x <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, x / 2.0)


def chi_square_test(observed, expected):
    """
    Pearson chi-square goodness-of-fit test.

    Returns (chi2 statistic, p-value, degrees of freedom), or None if not applicable.
    """
    observed = list(observed)
    expected = list(expected)
    if len(observed) != len(expected):
        raise ValueError("observed and expected must have the same length")
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    if len(pairs) < 2:
        return None
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    return chi2, chi_square_sf(chi2, df), df
