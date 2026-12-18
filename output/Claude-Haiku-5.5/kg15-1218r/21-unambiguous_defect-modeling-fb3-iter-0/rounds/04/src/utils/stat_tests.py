"""Statistical helper functions implemented with the standard library only."""
import math

_EPS = 3.0e-14
_FPMIN = 1.0e-300
_MAX_ITER = 300


def mean(values):
    """Arithmetic mean of a non-empty iterable of numbers."""
    values = list(values)
    if not values:
        raise ValueError("Cannot compute the mean of an empty sample.")
    return sum(values) / len(values)


def sample_variance(values):
    """Unbiased sample variance (n - 1 denominator)."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / (n - 1)


def one_sample_t_test(sample, population_mean):
    """Two-sided one-sample t-test. Returns (t statistic, p-value)."""
    sample = list(sample)
    n = len(sample)
    if n < 2:
        raise ValueError("At least two observations are required for a t-test.")
    sample_mean = mean(sample)
    std = math.sqrt(sample_variance(sample))
    df = n - 1
    if std == 0.0:
        if sample_mean == population_mean:
            return 0.0, 1.0
        return math.copysign(math.inf, sample_mean - population_mean), 0.0
    t_value = (sample_mean - population_mean) / (std / math.sqrt(n))
    x = df / (df + t_value * t_value)
    p_value = regularized_incomplete_beta(x, df / 2.0, 0.5)
    return t_value, min(1.0, max(0.0, p_value))


def chi_square_goodness_of_fit(observed, expected):
    """Chi-square goodness-of-fit test. Returns (statistic, p-value, df)."""
    if len(observed) != len(expected):
        raise ValueError("Observed and expected lengths differ.")
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    if len(pairs) < 2:
        raise ValueError("At least two categories with positive expected counts are required.")
    statistic = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    p_value = regularized_gamma_upper(df / 2.0, statistic / 2.0)
    return statistic, min(1.0, max(0.0, p_value)), df


def regularized_incomplete_beta(x, a, b):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _beta_continued_fraction(a, b, x) / a
    return 1.0 - bt * _beta_continued_fraction(b, a, 1.0 - x) / b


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


def regularized_gamma_upper(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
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
        lower = total * math.exp(log_prefix)
        return max(0.0, 1.0 - lower)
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
    return math.exp(log_prefix) * h
