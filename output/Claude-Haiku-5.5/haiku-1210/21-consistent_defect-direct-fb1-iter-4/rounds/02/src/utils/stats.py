"""Statistical helper functions implemented with the standard library."""

import math


def normal_two_sided_p(z: float) -> float:
    """Two-sided p-value for a standard normal statistic z."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi_square_survival(chi2: float, df: int) -> float:
    """Upper-tail probability P(X >= chi2) for a chi-square distribution."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if chi2 <= 0:
        return 1.0
    return _gammaincc(df / 2.0, chi2 / 2.0)


def _gammaincc(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _log_prefactor(a: float, x: float) -> float:
    return -x + a * math.log(x) - math.lgamma(a)


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(_log_prefactor(a, x))


def _gamma_continued_fraction(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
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
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(_log_prefactor(a, x)) * h
