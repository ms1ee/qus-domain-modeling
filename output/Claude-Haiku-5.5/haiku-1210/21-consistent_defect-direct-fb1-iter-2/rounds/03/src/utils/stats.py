import math


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_stdev(values):
    values = list(values)
    if not values:
        return 0.0
    avg = mean(values)
    return math.sqrt(sum((v - avg) ** 2 for v in values) / len(values))


def z_test_mean(sample, population):
    """One-sample two-sided Z-test of the sample mean against the population mean.

    Returns (z, p_value). The population standard deviation is used as sigma.
    """
    sample = list(sample)
    population = list(population)
    if not sample or not population:
        raise ValueError("sample and population must be non-empty")
    mu = mean(population)
    sigma = population_stdev(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(len(sample)))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p_value


def chi_square_statistic(observed, expected):
    total = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            total += (obs - exp) ** 2 / exp
    return total


def _regularized_gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _regularized_gamma_q_cf(a, x):
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _regularized_gamma_p_series(a, x))
    return min(1.0, max(0.0, _regularized_gamma_q_cf(a, x)))


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    if statistic <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, statistic / 2.0)
