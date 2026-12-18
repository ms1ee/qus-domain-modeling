"""Statistical helpers for the fairness report (standard library only)."""

import math

SIGNIFICANCE_LEVEL = 0.05


def normal_two_sided_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample_mean: float, population_mean: float,
                population_sd: float, n: int):
    """One-sample Z-test of a sample mean against the population mean.
    Returns (z, two-sided p-value), or (None, None) if not computable."""
    if n <= 0 or population_sd <= 0:
        return None, None
    z = (sample_mean - population_mean) / (population_sd / math.sqrt(n))
    return z, normal_two_sided_p(z)


def chi_square_statistic(observed: list, expected: list) -> float:
    stat = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            stat += (o - e) ** 2 / e
    return stat


def _regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    eps = 3e-14
    fpmin = 1e-300
    max_iter = 1000
    log_prefix = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series representation for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(max_iter):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)

    # Continued fraction (modified Lentz) for Q(a, x).
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, max_iter + 1):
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
    return math.exp(log_prefix) * h


def chi_square_sf(stat: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    return _regularized_gamma_q(df / 2.0, stat / 2.0)
