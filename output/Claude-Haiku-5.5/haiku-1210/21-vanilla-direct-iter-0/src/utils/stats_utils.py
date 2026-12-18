"""Statistical helpers used by the fairness report (standard library only)."""

import math
from typing import Dict, List, Sequence, Tuple

ALPHA = 0.05


def mean(values: Sequence[float]) -> float:
    """Arithmetic mean of a non-empty sequence."""
    return sum(values) / len(values)


def population_std(values: Sequence[float]) -> float:
    """Population standard deviation of a non-empty sequence."""
    mu = mean(values)
    return math.sqrt(sum((v - mu) ** 2 for v in values) / len(values))


def z_test_mean(sample: Sequence[float], population: Sequence[float]) -> Tuple[float, float, float, float]:
    """
    One-sample Z-test of the sample mean against the population mean.

    Returns (sample_mean, population_mean, z, two_sided_p_value).
    """
    if not sample or not population:
        raise ValueError("Sample and population must not be empty.")
    population_mean = mean(population)
    sample_mean = mean(sample)
    sigma = population_std(population)
    if sigma == 0:
        return sample_mean, population_mean, 0.0, 1.0
    standard_error = sigma / math.sqrt(len(sample))
    z = (sample_mean - population_mean) / standard_error
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return sample_mean, population_mean, z, p_value


def _gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("Invalid arguments for incomplete gamma function.")
    if x == 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction (modified Lentz) for Q(a, x)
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


def chi2_survival(chi2: float, df: int) -> float:
    """P(X >= chi2) for a chi-square distribution with df degrees of freedom."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return _gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_goodness_of_fit(
    observed: Dict[str, int], proportions: Dict[str, float]
) -> Tuple[float, int, float, Dict[str, float]]:
    """
    Chi-square goodness-of-fit test.

    Returns (chi2, degrees_of_freedom, p_value, expected_counts).
    """
    n = sum(observed.values())
    chi2 = 0.0
    expected: Dict[str, float] = {}
    for key, proportion in proportions.items():
        e = n * proportion
        o = observed.get(key, 0)
        expected[key] = e
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(proportions) - 1
    p_value = chi2_survival(chi2, df) if df > 0 else 1.0
    return chi2, df, p_value, expected


def conclusion_for(p_value: float) -> str:
    """Map a p-value to the fairness conclusion text."""
    if p_value > ALPHA:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (deviation detected)"
