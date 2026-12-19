"""Statistical helpers implemented with the standard library only.

Provides:
  - one-sample Student's t-test (two-sided p-value)
  - chi-square goodness-of-fit test (p-value via regularized upper incomplete gamma)
"""

import math
import statistics

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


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


def regularized_incomplete_beta(a, b, x):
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


def student_t_two_sided_p(t_value, df):
    """Two-sided p-value for Student's t distribution."""
    x = df / (df + t_value * t_value)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series (valid for x < a + 1)."""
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


def gamma_q(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, _gamma_cf(a, x))


def one_sample_t_test(sample, population_mean):
    """
    Two-sided one-sample t-test of sample mean against population_mean.
    Returns a dict or None if the test cannot be computed.
    """
    n = len(sample)
    if n < 2:
        return None
    sd = statistics.stdev(sample)
    if sd == 0:
        return None
    sample_mean = statistics.mean(sample)
    t_value = (sample_mean - population_mean) / (sd / math.sqrt(n))
    df = n - 1
    p_value = student_t_two_sided_p(t_value, df)
    return {
        "n": n,
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "t": t_value,
        "df": df,
        "p_value": p_value,
    }


def chi_square_test(observed, expected):
    """
    Chi-square goodness-of-fit test.
    Returns a dict or None if degrees of freedom < 1 or expected counts are invalid.
    """
    if len(observed) != len(expected):
        return None
    df = len(observed) - 1
    if df < 1:
        return None
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        chi2 += (o - e) ** 2 / e
    p_value = gamma_q(df / 2.0, chi2 / 2.0)
    return {"chi2": chi2, "df": df, "p_value": p_value}
