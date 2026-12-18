"""Pure-Python statistical helpers (Z-test, Chi-squared test, t-test helper)."""

import math


def mean(values):
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def variance(values):
    """Sample variance (n - 1 denominator)."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / (n - 1)


def population_std(values):
    """Population standard deviation (n denominator)."""
    if not values:
        raise ValueError("population_std() requires at least one value")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p(z):
    """Two-sided p-value of the standard normal distribution."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population_mean, population_sigma):
    """Two-sided one-sample Z-test of a sample mean against a population mean.

    Uses the known (population) standard deviation.
    Returns (z, p), or (None, None) if the sample is empty.
    """
    n = len(sample)
    if n < 1:
        return None, None
    m = mean(sample)
    if population_sigma <= 0:
        if m == population_mean:
            return 0.0, 1.0
        return math.copysign(math.inf, m - population_mean), 0.0
    z = (m - population_mean) / (population_sigma / math.sqrt(n))
    return z, normal_two_sided_p(z)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test. Returns (t, p) or (None, None) if n < 2."""
    n = len(sample)
    if n < 2:
        return None, None
    m = mean(sample)
    s2 = variance(sample)
    if s2 == 0:
        if m == mu:
            return 0.0, 1.0
        return math.copysign(math.inf, m - mu), 0.0
    t = (m - mu) / math.sqrt(s2 / n)
    return t, student_t_two_sided_p(t, n - 1)


def student_t_two_sided_p(t, df):
    """Two-sided p-value of Student's t distribution via the regularized incomplete beta."""
    x = df / (df + t * t)
    return _betai(df / 2.0, 0.5, x)


def chi_square_gof(observed, expected):
    """Chi-squared goodness-of-fit. Returns (chi2, df, p) or (chi2, 0, None) if df < 1."""
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    if df < 1:
        return chi2, 0, None
    return chi2, df, _gammaincc(df / 2.0, chi2 / 2.0)


# ---------------------------------------------------------------- internals
_EPS = 3e-14
_FPMIN = 1e-300
_MAXIT = 300


def _betacf(a, b, x):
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
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            break
    return h


def _betai(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gammaincc(s, x):
    """Regularized upper incomplete gamma Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAXIT):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    b = x + 1.0 - s
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT + 1):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < _EPS:
            break
    return math.exp(log_prefix) * h
