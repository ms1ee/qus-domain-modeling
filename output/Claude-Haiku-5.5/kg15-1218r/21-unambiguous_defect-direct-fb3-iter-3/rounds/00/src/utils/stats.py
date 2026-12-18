"""Statistical helpers implemented with the standard library only.

Provides a two-sided one-sample t-test and a chi-square goodness-of-fit p-value.
The p-values are computed through the regularized incomplete beta and
regularized incomplete gamma functions (continued fraction expansions).
"""

import math
import statistics

_EPS = 3e-12
_FPMIN = 1e-300
_MAXIT = 300


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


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


def regularized_incomplete_beta(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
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


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0 or x < 0:
        raise ValueError("invalid arguments for regularized_gamma_q")
    if x == 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAXIT * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, 1.0 - p)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT * 10):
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
    return math.exp(-x + a * math.log(x) - gln) * h


def t_two_sided_p(t, df):
    """Two-sided p-value of a Student t statistic with df degrees of freedom."""
    if df <= 0:
        return 1.0
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test of H0: population mean equals mu.

    Returns (t statistic, degrees of freedom, two-sided p-value),
    or None when the sample has fewer than two values.
    """
    sample = list(sample)
    n = len(sample)
    if n < 2:
        return None
    xbar = mean(sample)
    s = statistics.stdev(sample)
    df = n - 1
    if s == 0:
        if xbar == mu:
            return 0.0, df, 1.0
        return math.copysign(math.inf, xbar - mu), df, 0.0
    t = (xbar - mu) / (s / math.sqrt(n))
    return t, df, t_two_sided_p(t, df)


def chi_square_p_value(chi2, df):
    """Upper-tail p-value of a chi-square statistic. Returns None if df < 1."""
    if df < 1:
        return None
    if chi2 <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)
