import math


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("mean of an empty sequence is undefined")
    return sum(values) / len(values)


def population_std(values):
    values = list(values)
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test_mean(sample, population):
    """Two-sided Z-test of the sample mean against the population mean.

    Returns (z, p_value), or None if the test is not applicable.
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return None
    sigma = population_std(population)
    if sigma == 0:
        return None
    mu = mean(population)
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return z, p_value


def chi_square_statistic(observed, expected):
    total = 0.0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        total += (o - e) ** 2 / e
    return total


_FPMIN = 1e-300
_EPS = 1e-15
_ITMAX = 10000


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(_ITMAX):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _ITMAX + 1):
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


def regularized_gamma_q(a, x):
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("degrees of freedom must be positive")
    if x <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, x / 2.0)))
