"""Statistical helpers implemented with the standard library only.

Provides a one-sample two-sided t-test and a chi-square goodness-of-fit test,
with p-values computed through regularized incomplete beta / gamma functions.
"""

import math

_EPS = 3e-12
_FPMIN = 1e-300
_MAXIT = 300


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def one_sample_t_test(sample, mu: float):
    """Two-sided one-sample t-test. Returns (t statistic, p-value)."""
    sample = list(sample)
    n = len(sample)
    if n < 2:
        return 0.0, 1.0
    m = mean(sample)
    variance = sum((x - m) ** 2 for x in sample) / (n - 1)
    sd = math.sqrt(variance)
    if sd == 0.0:
        if m == mu:
            return 0.0, 1.0
        return math.inf, 0.0
    t_stat = (m - mu) / (sd / math.sqrt(n))
    p_value = two_sided_t_p_value(t_stat, n - 1)
    return t_stat, p_value


def two_sided_t_p_value(t_stat: float, df: float) -> float:
    if df <= 0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return _clamp(_betainc(df / 2.0, 0.5, x))


def chi_square_goodness_of_fit(observed, expected_probs):
    """Chi-square goodness-of-fit test.

    observed: list of observed counts.
    expected_probs: list of expected probabilities (same length).
    Returns (chi-square statistic, p-value, degrees of freedom).
    """
    observed = list(observed)
    expected_probs = list(expected_probs)
    total = sum(observed)
    k = len(observed)
    if total == 0 or k < 2:
        return 0.0, 1.0, 0

    chi2 = 0.0
    for obs, prob in zip(observed, expected_probs):
        expected = total * prob
        if expected <= 0:
            continue
        chi2 += (obs - expected) ** 2 / expected

    df = k - 1
    p_value = _clamp(_gammaincc(df / 2.0, chi2 / 2.0))
    return chi2, p_value, df


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


# ---------------------------------------------------------------------- #
# Regularized incomplete beta function
# ---------------------------------------------------------------------- #
def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _betacf(a: float, b: float, x: float) -> float:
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


# ---------------------------------------------------------------------- #
# Regularized upper incomplete gamma function
# ---------------------------------------------------------------------- #
def _gammaincc(a: float, x: float) -> float:
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a: float, x: float) -> float:
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_MAXIT):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a: float, x: float) -> float:
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT + 1):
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
