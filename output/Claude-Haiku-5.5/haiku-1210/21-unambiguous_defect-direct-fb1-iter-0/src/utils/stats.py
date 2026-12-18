"""Statistical tests implemented with the standard library only."""

import math


def mean(values: list) -> float:
    """Arithmetic mean of a non-empty list."""
    return sum(values) / len(values)


_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 300


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (Lentz's method)."""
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


def regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gamma_series(a: float, x: float) -> float:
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


def _gamma_cf(a: float, x: float) -> float:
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


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def one_sample_t_test(sample: list, mu: float):
    """Two-sided one-sample t-test.

    Returns (t statistic, degrees of freedom, two-sided p-value).
    """
    n = len(sample)
    if n < 2:
        raise ValueError("At least two observations are required")
    m = mean(sample)
    variance = sum((x - m) ** 2 for x in sample) / (n - 1)
    standard_error = math.sqrt(variance / n)
    if standard_error == 0.0:
        if m == mu:
            t = 0.0
            p = 1.0
        else:
            t = math.copysign(math.inf, m - mu)
            p = 0.0
    else:
        t = (m - mu) / standard_error
        df = n - 1
        x = df / (df + t * t)
        p = regularized_incomplete_beta(x, df / 2.0, 0.5)
        return t, df, min(1.0, max(0.0, p))
    return t, n - 1, p


def chi_square_test(observed: list, expected: list):
    """Chi-square goodness-of-fit test.

    Returns (chi-square statistic, degrees of freedom, p-value).
    """
    chi2 = 0.0
    used = 0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
            used += 1
    df = used - 1
    if df <= 0:
        return 0.0, 0, 1.0
    p = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, min(1.0, max(0.0, p))
