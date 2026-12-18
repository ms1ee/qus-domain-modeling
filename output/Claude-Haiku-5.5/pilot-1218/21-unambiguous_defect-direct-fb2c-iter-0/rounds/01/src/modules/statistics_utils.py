"""Statistical helpers implemented with the standard library only.

Provides a one-sample two-sided Student t-test and a chi-square
goodness-of-fit test, using regularized incomplete beta and gamma functions.
"""
import math

_EPS = 3e-12
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    return sum(values) / len(values) if values else 0.0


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


def regularized_beta(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        # Series representation of P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return 1.0 - p
    # Continued fraction representation of Q(a, x).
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
    return math.exp(-x + a * math.log(x) - gln) * h


def t_two_sided_p(t, df):
    """Two-sided p-value of a Student t statistic with df degrees of freedom."""
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return regularized_beta(df / 2.0, 0.5, x)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test of the sample mean against mu.

    Returns (t statistic, degrees of freedom, p-value).
    Requires at least two observations.
    """
    n = len(sample)
    if n < 2:
        raise ValueError("at least two observations are required")
    m = mean(sample)
    df = n - 1
    variance = sum((x - m) ** 2 for x in sample) / df
    if variance == 0:
        if m == mu:
            return 0.0, df, 1.0
        return math.copysign(math.inf, m - mu), df, 0.0
    t = (m - mu) / math.sqrt(variance / n)
    return t, df, t_two_sided_p(t, df)


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi-square statistic, degrees of freedom, p-value).
    """
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    if df <= 0:
        return chi2, 0, 1.0
    p = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p
