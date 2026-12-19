"""Statistical helpers implemented with the standard library only.

Provides a one-sample t-test (two-sided p-value via the Student t distribution)
and a chi-square goodness-of-fit test (p-value via the regularized upper
incomplete gamma function).
"""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    """Arithmetic mean of a non-empty sequence of numbers."""
    if not values:
        raise ValueError("empty sequence")
    return sum(values) / len(values)


def sample_variance(values):
    """Unbiased sample variance (n - 1 denominator)."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return sum((x - m) ** 2 for x in values) / (n - 1)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test.

    Returns (t statistic, two-sided p-value). If the sample has fewer than two
    observations the test is not defined and (0.0, 1.0) is returned.
    """
    n = len(sample)
    if n < 2:
        return 0.0, 1.0
    m = mean(sample)
    s = math.sqrt(sample_variance(sample))
    if s == 0.0:
        if m == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, m - mu), 0.0
    t = (m - mu) / (s / math.sqrt(n))
    df = n - 1
    p = betainc(df / 2.0, 0.5, df / (df + t * t))
    return t, min(1.0, max(0.0, p))


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Categories with non-positive expected counts are ignored.
    Returns (chi-square statistic, degrees of freedom, p-value).
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    k = len(pairs)
    if k < 2:
        return 0.0, 0, 1.0
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = k - 1
    p = gammaincc(df / 2.0, chi2 / 2.0)
    return chi2, df, min(1.0, max(0.0, p))


def betainc(a, b, x):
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


def gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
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


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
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
