"""Statistical helpers implemented with the standard library only."""

import math


def mean(values: list[float]) -> float:
    """Arithmetic mean of a non-empty sequence."""
    if not values:
        raise ValueError("values must not be empty")
    return sum(values) / len(values)


def population_std(values: list[float]) -> float:
    """Population standard deviation of a non-empty sequence."""
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def two_sided_p_from_z(z: float) -> float:
    """Two-sided p-value of a standard normal Z statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi_square_sf(chi2: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if chi2 <= 0:
        return 1.0
    return _gamma_q(df / 2.0, chi2 / 2.0)


def _gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < 0 or a <= 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x == 0:
        return 1.0
    eps = 1e-12
    fpmin = 1e-300
    log_gamma = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p = total * math.exp(-x + a * math.log(x) - log_gamma)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x).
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
    q = math.exp(-x + a * math.log(x) - log_gamma) * h
    return max(0.0, min(1.0, q))
