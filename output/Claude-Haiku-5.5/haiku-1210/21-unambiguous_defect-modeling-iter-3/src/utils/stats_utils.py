"""Statistical helper functions implemented with the standard library only."""

import math

_MAX_ITER = 500
_EPS = 1e-12
_TINY = 1e-300


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    return sum(values) / len(values)


def _beta_continued_fraction(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _TINY:
        d = _TINY
    d = 1.0 / d
    h = d
    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + aa / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + aa / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return h


def regularized_incomplete_beta(x, a, b):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                 + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1.0 - front * _beta_continued_fraction(b, a, 1.0 - x) / b


def regularized_gamma_q(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if s <= 0:
        raise ValueError("s must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    log_gamma = math.lgamma(s)
    if x < s + 1.0:
        # Series representation for P(s, x)
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + s * math.log(x) - log_gamma)
        return 1.0 - p
    # Continued fraction for Q(s, x)
    b = x + 1.0 - s
    c = 1.0 / _TINY
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < _TINY:
            d = _TINY
        c = b + an / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + s * math.log(x) - log_gamma) * h


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if statistic <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, statistic / 2.0)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test.

    Returns (t_statistic, p_value, degrees_of_freedom).
    t_statistic and p_value are None when the sample has fewer than 2 values.
    """
    n = len(sample)
    if n < 2:
        return None, None, n - 1
    m = sum(sample) / n
    variance = sum((x - m) ** 2 for x in sample) / (n - 1)
    sd = math.sqrt(variance)
    df = n - 1
    if sd == 0:
        if m == mu:
            return 0.0, 1.0, df
        return math.copysign(math.inf, m - mu), 0.0, df
    t = (m - mu) / (sd / math.sqrt(n))
    x = df / (df + t * t)
    p = regularized_incomplete_beta(x, df / 2.0, 0.5)
    return t, p, df
