"""Statistical tests implemented with the standard library only."""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAXIT = 300


def _betacf(a, b, x):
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
    for m in range(1, _MAXIT + 1):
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


def _betainc(a, b, x):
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


def _gammainc_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for P(a, x), then Q = 1 - P
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAXIT * 4):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefactor))
    # Continued fraction for Q(a, x)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT * 4):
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
    return min(1.0, math.exp(log_prefactor) * h)


def t_two_sided_p(t_value, df):
    """Two-sided p-value of Student's t distribution."""
    if df <= 0:
        return 1.0
    if math.isinf(t_value):
        return 0.0
    x = df / (df + t_value * t_value)
    return _betainc(df / 2.0, 0.5, x)


def one_sample_t_test(sample, mu):
    """One-sample t-test of H0: population mean == mu.

    Returns (t_statistic, degrees_of_freedom, two_sided_p_value).
    Requires at least 2 observations.
    """
    n = len(sample)
    if n < 2:
        raise ValueError("At least 2 observations are required for a t-test.")
    mean = sum(sample) / n
    variance = sum((x - mean) ** 2 for x in sample) / (n - 1)
    df = n - 1
    if variance == 0.0:
        if mean == mu:
            return 0.0, df, 1.0
        return math.copysign(math.inf, mean - mu), df, 0.0
    t_value = (mean - mu) / math.sqrt(variance / n)
    return t_value, df, t_two_sided_p(t_value, df)


def chi_square_gof(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (statistic, degrees_of_freedom, p_value); degrees_of_freedom is None
    when there are not enough categories to test.
    """
    stat = 0.0
    categories = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        stat += (obs - exp) ** 2 / exp
        categories += 1
    df = categories - 1
    if df < 1:
        return stat, None, None
    p_value = _gammainc_upper(df / 2.0, stat / 2.0)
    return stat, df, p_value
