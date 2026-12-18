"""Statistical helpers implemented with the standard library only."""

import math

_EPS = 3.0e-14
_FPMIN = 1.0e-300
_MAX_ITER = 500


def mean(values):
    return sum(values) / len(values)


def sample_stdev(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)


# ---------------------------------------------------------------- incomplete beta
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


def regularized_incomplete_beta(x, a, b):
    """I_x(a, b): regularized incomplete beta function."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


# ---------------------------------------------------------------- incomplete gamma
def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series (x < a + 1)."""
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


def _gamma_q_cf(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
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
    """Q(a, x) = 1 - P(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_cf(a, x)


# ---------------------------------------------------------------- tests
def t_two_sided_p(t, df):
    """Two-sided p-value of Student's t distribution."""
    if df <= 0:
        return None
    x = df / (df + t * t)
    return regularized_incomplete_beta(x, df / 2.0, 0.5)


def one_sample_t_test(sample, mu):
    """One-sample t-test of the sample mean against mu.

    Returns (t statistic, degrees of freedom, two-sided p-value), or None when n < 2.
    """
    n = len(sample)
    if n < 2:
        return None
    m = mean(sample)
    s = sample_stdev(sample)
    df = n - 1
    if s == 0.0:
        if m == mu:
            return 0.0, df, 1.0
        return (float("inf") if m > mu else float("-inf")), df, 0.0
    t_stat = (m - mu) / (s / math.sqrt(n))
    return t_stat, df, t_two_sided_p(t_stat, df)


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi2 statistic, degrees of freedom, p-value), or None when df < 1.
    """
    k = len(observed)
    df = k - 1
    if df < 1:
        return None
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
    p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p_value
