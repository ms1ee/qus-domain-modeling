"""Statistical helpers implemented with the standard library only."""

import math


_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 300


def mean(values):
    if not values:
        raise ValueError("values must not be empty")
    return sum(values) / len(values)


def sample_variance(values):
    if len(values) < 2:
        raise ValueError("at least two values are required")
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / (len(values) - 1)


def population_std(values):
    """Population standard deviation (divisor n)."""
    if not values:
        raise ValueError("values must not be empty")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz method)."""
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


def regularized_incomplete_beta(x, a, b):
    """I_x(a, b), the regularized incomplete beta function."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_q(a, x):
    """Q(a, x), the regularized upper incomplete gamma function."""
    if x <= 0.0:
        return 1.0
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
        p = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    return regularized_gamma_q(df / 2.0, x / 2.0)


def chi_square_gof(observed, expected):
    """Chi-square goodness-of-fit. Returns (statistic, df, p_value)."""
    statistic = 0.0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            raise ValueError("expected counts must be positive")
        statistic += (obs - exp) ** 2 / exp
    df = len(observed) - 1
    return statistic, df, chi_square_sf(statistic, df)


def normal_two_sided_p(z_value):
    """Two-sided p-value of a standard normal statistic: 2 * (1 - Phi(|z|))."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_one_sample(sample, mu, sigma):
    """Two-sided one-sample Z-test with known population sigma.

    Returns (z_statistic, p_value).
    """
    n = len(sample)
    if n < 1:
        raise ValueError("sample must not be empty")
    m = mean(sample)
    se = sigma / math.sqrt(n)
    if se == 0.0:
        if m == mu:
            return 0.0, 1.0
        return (math.inf if m > mu else -math.inf), 0.0
    z_value = (m - mu) / se
    return z_value, normal_two_sided_p(z_value)
