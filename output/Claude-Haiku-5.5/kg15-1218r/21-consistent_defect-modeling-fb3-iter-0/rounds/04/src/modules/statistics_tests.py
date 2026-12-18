"""Statistical tests used by the fairness report (standard library only)."""

import math
from dataclasses import dataclass
from typing import Optional, Sequence

_EPS = 3.0e-12
_FPMIN = 1.0e-300
_MAX_ITER = 500


@dataclass
class StatisticalTest:
    """Result of a statistical test."""

    test_type: str
    statistic: float
    p_value: float
    degrees_of_freedom: Optional[int] = None

    def passed(self, alpha: float = 0.05) -> bool:
        """Return True when the test is consistent with randomness (p > alpha)."""
        return self.p_value > alpha


def mean(values: Sequence[float]) -> float:
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    if not values:
        raise ValueError("cannot compute the mean of an empty sequence")
    return sum(values) / len(values)


def population_std(values: Sequence[float], center: Optional[float] = None) -> float:
    """Population standard deviation of a non-empty sequence."""
    values = list(values)
    if not values:
        raise ValueError("cannot compute the deviation of an empty sequence")
    mu = mean(values) if center is None else center
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def normal_two_sided_p(z: float) -> float:
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample: Sequence[float], population: Sequence[float]) -> StatisticalTest:
    """Z-test comparing the sample mean with the population mean.

    The population standard deviation is used as the known sigma.
    """
    sample = list(sample)
    population = list(population)
    if not sample or not population:
        raise ValueError("Z-test requires non-empty samples")
    mu = mean(population)
    sigma = population_std(population, mu)
    if sigma == 0:
        return StatisticalTest("Z-test", 0.0, 1.0)
    z = (mean(sample) - mu) / (sigma / math.sqrt(len(sample)))
    return StatisticalTest("Z-test", z, normal_two_sided_p(z))


def _log_prefactor(a: float, x: float) -> float:
    return a * math.log(x) - x - math.lgamma(a)


def _gamma_p_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
    ap = a
    delta = 1.0 / a
    total = delta
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(_log_prefactor(a, x))


def _gamma_q_continued_fraction(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) by continued fraction (Lentz)."""
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(_log_prefactor(a, x)) * h


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_survival(x: float, df: int) -> float:
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def chi_square_test(observed: Sequence[float], expected: Sequence[float]) -> StatisticalTest:
    """Chi-square goodness-of-fit test. Cells with expected count 0 are ignored."""
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    if len(pairs) < 2:
        return StatisticalTest("Chi-square", 0.0, 1.0, 0)
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    return StatisticalTest("Chi-square", chi2, chi_square_survival(chi2, df), df)
