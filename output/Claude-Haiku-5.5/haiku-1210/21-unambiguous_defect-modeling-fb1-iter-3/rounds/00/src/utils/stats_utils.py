"""Pure-standard-library statistical tests (t-test and chi-square goodness of fit)."""

import math


def mean(values):
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def sample_std(values):
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((x - m) ** 2 for x in values) / (n - 1)
    return math.sqrt(variance)


def one_sample_t_test(sample, mu):
    """
    Two-sided one-sample t-test of H0: population mean == mu.
    Returns (t statistic, two-sided p-value, degrees of freedom).
    """
    sample = list(sample)
    n = len(sample)
    if n < 2:
        return 0.0, 1.0, 0
    m = mean(sample)
    s = sample_std(sample)
    df = n - 1
    if s == 0.0:
        if m == mu:
            return 0.0, 1.0, df
        return math.copysign(math.inf, m - mu), 0.0, df
    t_stat = (m - mu) / (s / math.sqrt(n))
    return t_stat, two_sided_t_pvalue(t_stat, df), df


def two_sided_t_pvalue(t_stat, df):
    if df <= 0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return _regularized_beta(df / 2.0, 0.5, x)


def chi_square_goodness_of_fit(observed, expected):
    """
    Pearson chi-square goodness-of-fit test.
    Returns (statistic, p-value, degrees of freedom). Categories with expected <= 0 are skipped.
    """
    stat = 0.0
    categories = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        stat += (obs - exp) ** 2 / exp
        categories += 1
    df = categories - 1
    if df < 1:
        return stat, 1.0, 0
    return stat, gammaincc(df / 2.0, stat / 2.0), df


def gammaincc(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _regularized_beta(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_front = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    front = math.exp(log_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_continued_fraction(a, b, x) / a
    return 1.0 - front * _beta_continued_fraction(b, a, 1.0 - x) / b


def _beta_continued_fraction(a, b, x):
    tiny = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-14:
            break
    return h
