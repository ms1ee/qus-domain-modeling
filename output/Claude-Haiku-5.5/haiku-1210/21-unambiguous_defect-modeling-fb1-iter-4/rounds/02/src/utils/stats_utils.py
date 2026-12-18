"""Statistical helpers implemented with the standard library only."""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    return sum(values) / len(values)


def sample_variance(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return sum((x - m) ** 2 for x in values) / (n - 1)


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
    """I_x(a, b) regularized incomplete beta function."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                 + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITER * 10):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_cf(a, x):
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


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_cf(a, x)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test. Returns (t, p_value, df) or None if n < 2."""
    n = len(sample)
    if n < 2:
        return None
    m = mean(sample)
    s2 = sample_variance(sample)
    df = n - 1
    if s2 == 0.0:
        if m == mu:
            return (0.0, 1.0, df)
        return (math.inf if m > mu else -math.inf, 0.0, df)
    t = (m - mu) / math.sqrt(s2 / n)
    x = df / (df + t * t)
    p = regularized_incomplete_beta(x, df / 2.0, 0.5)
    return (t, min(1.0, max(0.0, p)), df)


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit. Returns (statistic, p_value, df) or None."""
    if len(observed) < 2 or len(observed) != len(expected):
        return None
    stat = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        stat += (o - e) ** 2 / e
    df = len(observed) - 1
    p = regularized_gamma_q(df / 2.0, stat / 2.0)
    return (stat, min(1.0, max(0.0, p)), df)
