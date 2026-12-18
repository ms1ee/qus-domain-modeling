"""Statistical helpers: normal and chi-square p-values."""

import math


def two_sided_p_from_z(z):
    """Two-sided p-value for a standard normal z statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gammainc_upper_regularized(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if s <= 0:
        raise ValueError("Shape parameter must be positive.")
    if x < 0:
        raise ValueError("x must be non-negative.")
    if x == 0:
        return 1.0

    eps = 1e-12
    fpmin = 1e-300
    max_iter = 1000
    log_prefix = -x + s * math.log(x) - math.lgamma(s)

    if x < s + 1.0:
        # Series representation for P(s, x), then Q = 1 - P.
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(max_iter):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))

    # Continued fraction (Lentz's method) for Q(s, x).
    b = x + 1.0 - s
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, max_iter + 1):
        an = -i * (i - s)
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of the chi-square distribution."""
    if df <= 0 or chi2 <= 0:
        return 1.0
    return _gammainc_upper_regularized(df / 2.0, chi2 / 2.0)
