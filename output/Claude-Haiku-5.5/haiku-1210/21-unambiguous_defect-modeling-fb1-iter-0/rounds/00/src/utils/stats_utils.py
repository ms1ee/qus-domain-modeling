"""Pure standard-library statistics helpers.

Provides descriptive statistics, the Student t distribution tail probability
and the chi-square survival function, implemented via the regularized
incomplete beta and gamma functions.
"""

import math

_EPS = 3.0e-14
_FPMIN = 1.0e-300
_MAX_ITER = 500


def mean(values):
    """Arithmetic mean of a non-empty sequence of numbers."""
    values = list(values)
    if not values:
        raise ValueError("Cannot compute the mean of an empty sequence.")
    return sum(values) / len(values)


def sample_std(values):
    """Unbiased sample standard deviation (returns 0.0 when n < 2)."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)


def _beta_continued_fraction(a, b, x):
    """Continued fraction used by the regularized incomplete beta function."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, _MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = 1.0 + aa / c
        if abs(c) < _FPMIN:
            c = _FPMIN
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
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _beta_continued_fraction(a, b, x) / a
    return 1.0 - bt * _beta_continued_fraction(b, a, 1.0 - x) / b


def two_sided_t_pvalue(t_value, df):
    """Two-sided p-value of a Student t statistic with df degrees of freedom."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    x = df / (df + t_value * t_value)
    p = regularized_incomplete_beta(x, df / 2.0, 0.5)
    return min(1.0, max(0.0, p))


def regularized_gamma_q(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefactor = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAX_ITER * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p))
    b = x + 1.0 - s
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER * 10):
        an = -i * (i - s)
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
    return math.exp(log_prefactor) * h


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("Degrees of freedom must be positive.")
    if statistic <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, statistic / 2.0)
