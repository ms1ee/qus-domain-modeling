"""Statistical helpers implemented with the standard library only.

Provides a one-sample two-sided t-test and a chi-square goodness-of-fit test.
The p-values are computed through the regularized incomplete beta and gamma
functions (continued fraction / series expansions).
"""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def _betacf(a, b, x):
    """Continued fraction used by the regularized incomplete beta function."""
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


def t_two_sided_p(t_value, df):
    """Two-sided p-value of a Student t statistic with df degrees of freedom."""
    if math.isinf(t_value):
        return 0.0
    x = df / (df + t_value * t_value)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def regularized_upper_gamma(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        # Series expansion for the lower regularized gamma P(s, x).
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAX_ITER * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    # Continued fraction for Q(s, x).
    b = x + 1.0 - s
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER * 10):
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


def chi_square_sf(x_value, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return regularized_upper_gamma(df / 2.0, x_value / 2.0)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test.

    Returns (t statistic, degrees of freedom, two-sided p-value).
    """
    n = len(sample)
    if n < 2:
        raise ValueError("At least two observations are required for a t-test.")
    mean = sum(sample) / n
    variance = sum((value - mean) ** 2 for value in sample) / (n - 1)
    sd = math.sqrt(variance)
    df = n - 1
    if sd == 0.0:
        if mean == mu:
            return 0.0, df, 1.0
        return math.inf, df, 0.0
    t_value = (mean - mu) / (sd / math.sqrt(n))
    return t_value, df, t_two_sided_p(t_value, df)


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns (chi-square statistic, degrees of freedom, p-value).
    Categories with non-positive expected counts are ignored.
    """
    chi2 = 0.0
    valid = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        chi2 += (obs - exp) ** 2 / exp
        valid += 1
    df = valid - 1
    if df < 1:
        return chi2, 0, 1.0
    return chi2, df, chi_square_sf(chi2, df)
