"""Statistical helpers (t-test and chi-square test) implemented with the standard library."""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 300


def mean(values):
    """Arithmetic mean; returns 0.0 for an empty iterable."""
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def sample_std(values):
    """Sample standard deviation (n - 1 denominator); 0.0 when fewer than 2 values."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)


def _beta_continued_fraction(a, b, x):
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
        return bt * _beta_continued_fraction(a, b, x) / a
    return 1.0 - bt * _beta_continued_fraction(b, a, 1.0 - x) / b


def student_t_two_sided_p(t, df):
    """Two-sided p-value of Student's t distribution."""
    if math.isinf(t):
        return 0.0
    if df <= 0:
        return 1.0
    x = df / (df + t * t)
    p = regularized_incomplete_beta(df / 2.0, 0.5, x)
    return min(1.0, max(0.0, p))


def one_sample_t_test(sample, mu):
    """One-sample two-sided t-test of H0: population mean == mu. Returns (t, p_value)."""
    values = list(sample)
    n = len(values)
    if n < 2:
        return 0.0, 1.0
    m = mean(values)
    s = sample_std(values)
    if s == 0.0:
        if m == mu:
            return 0.0, 1.0
        return (math.inf if m > mu else -math.inf), 0.0
    t = (m - mu) / (s / math.sqrt(n))
    return t, student_t_two_sided_p(t, n - 1)


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
        if abs(delta - 1.0) < 1e-15:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit test. Returns (statistic, p_value, degrees_of_freedom)."""
    observed = list(observed)
    expected = list(expected)
    if len(observed) != len(expected):
        raise ValueError("observed and expected must have the same length")
    statistic = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        statistic += (o - e) ** 2 / e
    df = len(observed) - 1
    if df <= 0:
        return statistic, 1.0, 0
    p_value = regularized_gamma_q(df / 2.0, statistic / 2.0)
    return statistic, p_value, df
