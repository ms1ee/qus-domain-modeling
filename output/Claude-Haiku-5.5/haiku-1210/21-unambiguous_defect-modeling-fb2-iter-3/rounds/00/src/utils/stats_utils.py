"""Statistical helpers implemented with the standard library only.

Provides a one-sample two-sided t-test and a chi-square goodness-of-fit test.
P-values are computed from the regularized incomplete beta / gamma functions.
"""

import math

_EPSILON = 3.0e-14
_TINY = 1.0e-300
_MAX_ITERATIONS = 300


def mean(values):
    if not values:
        raise ValueError("mean of an empty sequence is undefined")
    return sum(values) / len(values)


def sample_std(values):
    """Sample standard deviation (n - 1 denominator)."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


# ----------------------------------------------------------------------
# Incomplete beta (for Student's t distribution)
# ----------------------------------------------------------------------
def _beta_continued_fraction(a, b, x):
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < _TINY:
        d = _TINY
    d = 1.0 / d
    h = d
    for m in range(1, _MAX_ITERATIONS + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + aa / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < _TINY:
            d = _TINY
        c = 1.0 + aa / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPSILON:
            break
    return h


def regularized_incomplete_beta(a, b, x):
    """I_x(a, b) for 0 <= x <= 1."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1.0 - front * _beta_continued_fraction(b, a, 1.0 - x) / b


def t_test_one_sample(sample, mu):
    """Two-sided one-sample t-test. Returns (t statistic, p-value)."""
    n = len(sample)
    if n < 2:
        raise ValueError("t-test requires at least 2 observations")
    m = mean(sample)
    s = sample_std(sample)
    if s == 0.0:
        if m == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, m - mu), 0.0
    t_stat = (m - mu) / (s / math.sqrt(n))
    df = n - 1
    x = df / (df + t_stat * t_stat)
    p_value = regularized_incomplete_beta(df / 2.0, 0.5, x)
    return t_stat, min(1.0, max(0.0, p_value))


# ----------------------------------------------------------------------
# Incomplete gamma (for chi-square distribution)
# ----------------------------------------------------------------------
def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) by series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAX_ITERATIONS):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPSILON:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) by continued fraction."""
    b = x + 1.0 - a
    c = 1.0 / _TINY
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITERATIONS + 1):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < _TINY:
            d = _TINY
        c = b + an / c
        if abs(c) < _TINY:
            c = _TINY
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPSILON:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, max(0.0, _gamma_continued_fraction(a, x)))


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit. Returns (chi2 statistic, degrees of freedom, p-value)."""
    k = len(observed)
    if k < 2:
        return 0.0, 0, 1.0
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = k - 1
    p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p_value
