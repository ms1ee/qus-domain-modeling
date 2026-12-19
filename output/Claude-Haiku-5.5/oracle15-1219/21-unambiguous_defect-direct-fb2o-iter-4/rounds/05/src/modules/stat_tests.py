"""Statistical helper functions implemented with the standard library only."""

import math


_EPS = 3.0e-14
_FPMIN = 1.0e-300
_MAXIT = 300


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation (n denominator)."""
    if not values:
        raise ValueError("population_std() requires at least one value")
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p(z):
    """Two-sided p-value of the standard normal distribution."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test(sample, population):
    """
    One-sample two-sided Z-test of H0: mean(sample) == mean(population).
    The population standard deviation is used as the known sigma.
    Returns (z statistic, p-value).
    """
    n = len(sample)
    if n < 1:
        raise ValueError("z_test() requires at least one sample value")
    mu = mean(population)
    sigma = population_std(population)
    sample_mean = mean(sample)
    if sigma == 0.0:
        if sample_mean == mu:
            return 0.0, 1.0
        return (float("inf") if sample_mean > mu else float("-inf")), 0.0
    z = (sample_mean - mu) / (sigma / math.sqrt(n))
    return z, normal_two_sided_p(z)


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


def regularized_incomplete_beta(a, b, x):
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


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAXIT * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, 1.0 - p)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT * 10):
        an = -i * (i - a)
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
    return math.exp(-x + a * math.log(x) - gln) * h


def chi_square_sf(chi2, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if df <= 0:
        return float("nan")
    return regularized_gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_gof(observed, expected):
    """
    Chi-square goodness-of-fit test.
    Returns (chi2 statistic, degrees of freedom, p-value).
    """
    if len(observed) != len(expected):
        raise ValueError("observed and expected must have the same length")
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    return chi2, df, chi_square_sf(chi2, df)
