"""Statistical helper functions implemented with the standard library only."""

import math

_EPS = 3.0e-14
_FPMIN = 1.0e-300
_MAX_ITER = 500


def normal_two_sided_p(z: float) -> float:
    """Two-sided p-value for a standard normal statistic z."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi_square_sf(x: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if x <= 0:
        return 1.0
    a = df / 2.0
    y = x / 2.0
    if y < a + 1.0:
        p_value = 1.0 - _gamma_series(a, y)
    else:
        p_value = _gamma_continued_fraction(a, y)
    return min(1.0, max(0.0, p_value))
