"""Statistical helpers (standard library only) for fairness verification."""

import math

_FPMIN = 1e-300
_EPS = 3e-14


def mean(values):
    return sum(values) / len(values)


def sample_std(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _FPMIN:
        d = _FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, 301):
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
    log_bt = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_p(a, x):
    """Regularized lower incomplete gamma function P(a, x)."""
    if x <= 0.0:
        return 0.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * _EPS:
                break
        return min(max(total * math.exp(log_prefix), 0.0), 1.0)

    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
    q = math.exp(log_prefix) * h
    return min(max(1.0 - q, 0.0), 1.0)


def one_sample_t_test(sample, population_mean):
    """
    Two-sided one-sample t-test.
    Returns (t statistic, p-value, degrees of freedom).
    Returns (None, None, df) when the sample is too small.
    """
    n = len(sample)
    df = n - 1
    if n < 2:
        return None, None, df
    sample_mean = mean(sample)
    s = sample_std(sample)
    if s == 0.0:
        if sample_mean == population_mean:
            return 0.0, 1.0, df
        return math.copysign(float("inf"), sample_mean - population_mean), 0.0, df
    t = (sample_mean - population_mean) / (s / math.sqrt(n))
    x = df / (df + t * t)
    p = regularized_incomplete_beta(x, df / 2.0, 0.5)
    return t, min(max(p, 0.0), 1.0), df


def chi_square_gof(observed, expected):
    """
    Chi-square goodness-of-fit test.
    Returns (chi2 statistic, p-value, degrees of freedom).
    """
    df = len(observed) - 1
    if df <= 0:
        return 0.0, 1.0, 0
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
    p = 1.0 - regularized_gamma_p(df / 2.0, chi2 / 2.0)
    return chi2, min(max(p, 0.0), 1.0), df
