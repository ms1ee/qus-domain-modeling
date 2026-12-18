"""Statistical helpers (standard library only): Z-test and chi-square test."""

import math

_EPS = 1e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_std(values):
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """Z-test comparing the sample mean with the population mean.

    The population standard deviation is treated as known (estimated from the
    whole population).
    """
    sample = list(sample)
    population = list(population)
    sample_mean = mean(sample)
    population_mean = mean(population)
    sigma = population_std(population)
    n = len(sample)

    if n == 0 or sigma == 0:
        return {
            "sample_mean": sample_mean,
            "population_mean": population_mean,
            "z": 0.0,
            "p_value": 1.0,
        }

    z = (sample_mean - population_mean) / (sigma / math.sqrt(n))
    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "z": z,
        "p_value": normal_two_sided_p(z),
    }


def _gamma_p_series(a, x):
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


def _gamma_q_continued_fraction(a, x):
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


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def chi_square_test(observed, expected):
    """Pearson chi-square goodness-of-fit test.

    Returns a dict with keys: chi2, df, p_value.
    """
    chi2 = 0.0
    used = 0
    for o, e in zip(observed, expected):
        if e <= 0:
            continue
        chi2 += (o - e) ** 2 / e
        used += 1
    df = used - 1
    if df <= 0:
        p_value = 1.0
    else:
        p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return {"chi2": chi2, "df": df, "p_value": p_value}
