"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation of a non-empty sequence."""
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p_value(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population):
    """Z-test comparing the sample mean with the population mean.

    The population standard deviation is used as the known sigma.
    Returns a dict with sample_mean, population_mean, population_std, z, p_value.
    """
    if not sample or not population:
        raise ValueError("样本和总体都不能为空")
    sample_mean = mean(sample)
    population_mean = mean(population)
    sigma = population_std(population)
    if sigma == 0:
        z = 0.0
    else:
        z = (sample_mean - population_mean) / (sigma / math.sqrt(len(sample)))
    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "population_std": sigma,
        "z": z,
        "p_value": normal_two_sided_p_value(z),
    }


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit statistic.

    Returns a dict with chi2, df, p_value.
    """
    if len(observed) != len(expected) or len(observed) < 2:
        raise ValueError("观测值与期望值数量不匹配或类别不足")
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
    df = len(observed) - 1
    return {"chi2": chi2, "df": df, "p_value": chi_square_sf(chi2, df)}


def chi_square_sf(x, df):
    """Survival function (upper tail probability) of the chi-square distribution."""
    if df <= 0:
        raise ValueError("自由度必须为正数")
    if x <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, x / 2.0)


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(2000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_prefix)


def _gamma_q_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b if b != 0 else 1.0 / tiny
    h = d
    for i in range(1, 2000):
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
        if abs(delta - 1.0) < 1e-14:
            break
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_prefix) * h
