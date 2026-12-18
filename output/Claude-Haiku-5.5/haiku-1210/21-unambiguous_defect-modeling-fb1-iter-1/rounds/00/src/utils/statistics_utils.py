"""Statistical helpers: t-test and chi-square goodness-of-fit with p-values.

Implemented with the standard library only, using the regularized incomplete
beta and gamma functions.
"""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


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


def regularized_incomplete_beta(a, b, x):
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


def student_t_two_sided_p(t_value, df):
    """Two-sided p-value of Student's t distribution."""
    if math.isinf(t_value):
        return 0.0
    x = df / (df + t_value * t_value)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def regularized_gamma_q(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if s <= 0:
        raise ValueError("s must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p_value)
    b = x + 1.0 - s
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - s)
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
    return math.exp(log_prefix) * h


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test. Returns (t statistic, p-value)."""
    n = len(sample)
    if n < 2:
        raise ValueError("one_sample_t_test requires at least two values")
    sample_mean = mean(sample)
    variance = sum((x - sample_mean) ** 2 for x in sample) / (n - 1)
    if variance == 0:
        if sample_mean == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, sample_mean - mu), 0.0
    t_value = (sample_mean - mu) / math.sqrt(variance / n)
    return t_value, student_t_two_sided_p(t_value, n - 1)


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit test. Returns (chi2, p-value, degrees of freedom)."""
    if len(observed) != len(expected) or len(observed) < 2:
        raise ValueError("chi_square_goodness_of_fit requires two or more matching categories")
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            raise ValueError("expected counts must be positive")
        chi2 += (obs - exp) ** 2 / exp
    df = len(observed) - 1
    return chi2, regularized_gamma_q(df / 2.0, chi2 / 2.0), df
