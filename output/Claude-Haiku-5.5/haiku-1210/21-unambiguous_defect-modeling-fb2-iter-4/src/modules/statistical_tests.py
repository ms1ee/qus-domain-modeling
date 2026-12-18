"""Statistical helper functions used by the fairness report.

Implements a one-sample Z-test (known population standard deviation),
a one-sample t-test and a chi-squared goodness-of-fit test using only the
standard library.
"""

import math
from dataclasses import dataclass

ALPHA = 0.05
_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 300


@dataclass
class StatisticalTest:
    name: str
    statistic: float
    p_value: float
    df: int


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    return sum(values) / len(values)


def sample_std(values):
    """Sample standard deviation (ddof = 1). Returns 0.0 for fewer than two values."""
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def population_std(values):
    """Population standard deviation (ddof = 0)."""
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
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


def _betainc(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gammaincc(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAX_ITER):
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
    for i in range(1, _MAX_ITER + 1):
        an = -i * (i - s)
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
    return min(1.0, max(0.0, math.exp(log_prefix) * h))


def z_test_mean(sample, population_mean, population_std_dev):
    """Two-sided one-sample Z-test of the sample mean against population_mean,
    using the known population standard deviation.

    Returns a StatisticalTest, or None if the sample is empty.
    """
    n = len(sample)
    if n == 0:
        return None
    m = mean(sample)
    if population_std_dev <= 0.0:
        if m == population_mean:
            statistic, p_value = 0.0, 1.0
        else:
            statistic = math.copysign(math.inf, m - population_mean)
            p_value = 0.0
        return StatisticalTest("Z-test", statistic, p_value, 0)
    z_value = (m - population_mean) / (population_std_dev / math.sqrt(n))
    p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
    return StatisticalTest("Z-test", z_value, min(1.0, max(0.0, p_value)), 0)


def one_sample_t_test(sample, population_mean):
    """Two-sided one-sample t-test. Returns None if fewer than two observations."""
    n = len(sample)
    if n < 2:
        return None
    m = mean(sample)
    s = sample_std(sample)
    df = n - 1
    if s == 0.0:
        if m == population_mean:
            statistic, p_value = 0.0, 1.0
        else:
            statistic = math.copysign(math.inf, m - population_mean)
            p_value = 0.0
        return StatisticalTest("One-sample t-test", statistic, p_value, df)
    t_value = (m - population_mean) / (s / math.sqrt(n))
    p_value = _betainc(df / 2.0, 0.5, df / (df + t_value * t_value))
    return StatisticalTest("One-sample t-test", t_value, min(1.0, max(0.0, p_value)), df)


def chi_square_goodness_of_fit(observed, expected_proportions):
    """Chi-squared goodness-of-fit test.

    observed: dict category -> observed count
    expected_proportions: dict category -> expected proportion (need not sum to 1)

    Returns a StatisticalTest, or None if fewer than two categories have a
    positive expected proportion or there are no observations.
    """
    categories = [c for c, p in expected_proportions.items() if p > 0]
    if len(categories) < 2:
        return None
    total = sum(observed.get(c, 0) for c in categories)
    if total == 0:
        return None
    prop_sum = sum(expected_proportions[c] for c in categories)
    chi_square = 0.0
    for c in categories:
        expected = total * expected_proportions[c] / prop_sum
        diff = observed.get(c, 0) - expected
        chi_square += diff * diff / expected
    df = len(categories) - 1
    p_value = _gammaincc(df / 2.0, chi_square / 2.0)
    return StatisticalTest("Chi-squared test", chi_square, p_value, df)
