"""Pure statistical helpers (standard library only) for fairness verification."""

import math
import statistics
from typing import List, Sequence, Tuple


def two_sided_p_from_z(z: float) -> float:
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_p_series(a: float, x: float) -> float:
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
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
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


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_sf(x: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if x <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, x / 2.0)))


def z_test_mean(sample: Sequence[float], population: Sequence[float]) -> Tuple[float, float]:
    """One-sample Z-test of the sample mean against the population mean.

    Returns (z statistic, two-sided p-value). Returns (0.0, 1.0) when the test
    cannot be computed (empty sample or zero variance).
    """
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    mu = sum(population) / len(population)
    sigma = statistics.stdev(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (sum(sample) / n - mu) / (sigma / math.sqrt(n))
    return z, two_sided_p_from_z(z)


def chi_square_test(observed: Sequence[float], expected: Sequence[float]) -> Tuple[float, int, float]:
    """Pearson chi-square goodness-of-fit test.

    Returns (chi2 statistic, degrees of freedom, p-value). Categories with an
    expected count of zero are ignored.
    """
    chi2 = 0.0
    categories = 0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
            categories += 1
    df = categories - 1
    if df <= 0:
        return 0.0, 0, 1.0
    return chi2, df, chi_square_sf(chi2, df)
