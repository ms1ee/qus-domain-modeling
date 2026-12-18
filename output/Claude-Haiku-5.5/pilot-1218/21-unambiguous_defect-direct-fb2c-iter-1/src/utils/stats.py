"""Statistical tests implemented with the Python standard library only.

- one_sample_t_test: compares a sample mean against a reference mean.
- chi_square_gof_test: chi-square goodness-of-fit test for category counts.
"""

import math


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, 301):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < 3e-14:
            break
    return h


def _betainc_regularized(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gammainc_upper_regularized(s: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        # Series expansion for P(s, x), then Q = 1 - P.
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction for Q(s, x).
    fpmin = 1e-300
    b = x + 1.0 - s
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(log_prefix) * h


def t_two_sided_p_value(t: float, df: float) -> float:
    """Two-sided p-value of a Student's t statistic."""
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return _betainc_regularized(df / 2.0, 0.5, x)


def chi_square_survival(chi2: float, df: float) -> float:
    """Survival function P(X >= chi2) for a chi-square distribution."""
    return _gammainc_upper_regularized(df / 2.0, chi2 / 2.0)


def one_sample_t_test(sample: list, mu: float):
    """Two-sided one-sample t-test.

    Returns (t_statistic, p_value), or (None, None) when there are fewer
    than two observations.
    """
    n = len(sample)
    if n < 2:
        return None, None
    mean = sum(sample) / n
    variance = sum((x - mean) ** 2 for x in sample) / (n - 1)
    standard_error = math.sqrt(variance / n)
    if standard_error == 0.0:
        if mean == mu:
            return 0.0, 1.0
        return math.inf, 0.0
    t = (mean - mu) / standard_error
    p = t_two_sided_p_value(t, n - 1)
    return t, p


def chi_square_gof_test(observed: list, expected: list):
    """Chi-square goodness-of-fit test.

    Returns (chi2_statistic, degrees_of_freedom, p_value), or
    (None, None, None) when the test is not applicable.
    """
    df = len(observed) - 1
    if df < 1:
        return None, None, None
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    p = chi_square_survival(chi2, df)
    return chi2, df, p
