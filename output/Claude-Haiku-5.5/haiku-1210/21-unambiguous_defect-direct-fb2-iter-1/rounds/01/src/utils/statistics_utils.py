"""Pure standard-library statistics helpers (means, Z-test, t-test, chi-squared test)."""

import math

_MAX_ITER = 300
_EPS = 3e-14
_FPMIN = 1e-300


def mean(values: list) -> float:
    """Arithmetic mean of a non-empty list of numbers."""
    return sum(values) / len(values)


def sample_stdev(values: list) -> float:
    """Sample standard deviation (n - 1 denominator)."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / (n - 1)
    return math.sqrt(variance)


def population_stdev(values: list) -> float:
    """Population standard deviation (n denominator)."""
    n = len(values)
    if n == 0:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((x - m) ** 2 for x in values) / n)


def z_test(sample: list, mu: float, sigma: float):
    """One-sample two-sided Z-test with known (or estimated) population sigma.

    Returns (z statistic, two-sided p-value).
    """
    n = len(sample)
    if n < 1:
        raise ValueError("at least 1 observation is required for a Z-test")
    m = mean(sample)
    if sigma <= 0:
        if m == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, m - mu), 0.0
    z = (m - mu) / (sigma / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p


def _betacf(a: float, b: float, x: float) -> float:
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


def regularized_beta(a: float, b: float, x: float) -> float:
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
        + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p(t: float, df: float) -> float:
    """Two-sided p-value of a Student t statistic."""
    if df <= 0:
        return 1.0
    x = df / (df + t * t)
    return regularized_beta(df / 2.0, 0.5, x)


def one_sample_t_test(sample: list, mu: float):
    """One-sample two-sided t-test. Returns (t, p-value, df)."""
    n = len(sample)
    if n < 2:
        raise ValueError("at least 2 observations are required for a t-test")
    m = mean(sample)
    s = sample_stdev(sample)
    df = n - 1
    if s == 0.0:
        if m == mu:
            return 0.0, 1.0, df
        return math.copysign(math.inf, m - mu), 0.0, df
    t = (m - mu) / (s / math.sqrt(n))
    return t, t_two_sided_p(t, df), df


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(log_prefix)
        return 1.0 - p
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
    return math.exp(log_prefix) * h


def chi_square_gof(observed: list, expected: list):
    """Chi-squared goodness-of-fit test. Returns (chi2, degrees of freedom, p-value)."""
    if len(observed) != len(expected):
        raise ValueError("observed and expected must have the same length")
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    if df <= 0:
        return chi2, df, 1.0
    p = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p
