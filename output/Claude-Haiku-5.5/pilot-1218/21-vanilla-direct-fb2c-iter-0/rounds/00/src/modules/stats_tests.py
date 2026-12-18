"""Statistical helper functions implemented with the standard library only."""

import math


def normal_two_tailed_p_value(z):
    """Two-tailed p-value of a standard normal statistic z."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of a chi-square statistic with df degrees of freedom."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if chi2 <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("Parameter a must be positive.")
    if x < 0:
        raise ValueError("Parameter x must be non-negative.")
    if x == 0:
        return 1.0

    log_prefix = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series representation for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p_value = total * math.exp(log_prefix)
        return min(1.0, max(0.0, 1.0 - p_value))

    # Continued fraction representation (modified Lentz's method) for Q(a, x).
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
    return min(1.0, max(0.0, math.exp(log_prefix) * h))
