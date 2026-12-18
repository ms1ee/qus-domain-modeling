"""Statistical helpers implemented with the standard library only.

Provides a one-sample t-test (two-sided p-value) and a chi-square
goodness-of-fit test (upper-tail p-value).
"""

import math


_EPS = 3e-12
_FPMIN = 1e-300
_MAX_ITER = 300


def mean(values):
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def sample_stdev(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / (n - 1)
    return math.sqrt(variance)


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz method)."""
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


def regularized_incomplete_beta(a, b, x):
    """I_x(a, b) for 0 <= x <= 1."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
             + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_test_one_sample(sample, mu):
    """Two-sided one-sample t-test. Returns (t, df, p_value)."""
    n = len(sample)
    if n < 2:
        raise ValueError("t-test requires at least two observations")
    m = mean(sample)
    s = sample_stdev(sample)
    df = n - 1
    if s == 0.0:
        if m == mu:
            return 0.0, df, 1.0
        t_value = math.copysign(math.inf, m - mu)
    else:
        t_value = (m - mu) / (s / math.sqrt(n))
    if math.isinf(t_value):
        return t_value, df, 0.0
    x = df / (df + t_value * t_value)
    p_value = regularized_incomplete_beta(df / 2.0, 0.5, x)
    return t_value, df, min(1.0, max(0.0, p_value))


def _gamma_series(a, x):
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


def _gamma_cf(a, x):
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
    """Upper regularized incomplete gamma Q(a, x)."""
    if a <= 0 or x < 0:
        raise ValueError("invalid arguments for regularized_gamma_q")
    if x == 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, min(1.0, 1.0 - _gamma_series(a, x)))
    return max(0.0, min(1.0, _gamma_cf(a, x)))


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi2, df, p_value, valid_cells) where valid_cells is the number of
    categories with a positive expected count.
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    k = len(pairs)
    if k < 2:
        raise ValueError("chi-square test requires at least two categories")
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = k - 1
    p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p_value, k
