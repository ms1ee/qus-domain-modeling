"""Pure standard-library statistics: Z-test and chi-square p-values."""

import math

_EPS = 3e-12
_FPMIN = 1e-300
_MAX_ITER = 300


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_std(values):
    """Population standard deviation (divide by N)."""
    values = list(values)
    n = len(values)
    if n == 0:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / n)


def normal_cdf(z):
    """Standard normal cumulative distribution function."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def z_test_mean(sample, population_mean, population_sigma):
    """Two-sided Z-test of a sample mean against a known population mean.

    Returns (z statistic, two-sided p-value).
    """
    sample = list(sample)
    n = len(sample)
    if n == 0:
        return 0.0, 1.0
    sample_mean = mean(sample)
    if population_sigma <= 0.0:
        if sample_mean == population_mean:
            return 0.0, 1.0
        return math.copysign(float("inf"), sample_mean - population_mean), 0.0
    z = (sample_mean - population_mean) / (population_sigma / math.sqrt(n))
    p = 2.0 * (1.0 - normal_cdf(abs(z)))
    return z, min(1.0, max(0.0, p))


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
    ln_bt = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log(1.0 - x)
    )
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    gln = math.lgamma(a)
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
        lower = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - lower))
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
    upper = math.exp(-x + a * math.log(x) - gln) * h
    return max(0.0, min(1.0, upper))


def chi_square_p_value(statistic, degrees_of_freedom):
    """Upper-tail p-value of the chi-square distribution."""
    if degrees_of_freedom <= 0:
        return 1.0
    return regularized_gamma_upper(degrees_of_freedom / 2.0, statistic / 2.0)
