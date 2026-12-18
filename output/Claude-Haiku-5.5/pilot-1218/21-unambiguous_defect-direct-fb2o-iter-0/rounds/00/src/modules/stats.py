"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    return sum(values) / len(values)


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
    max_iter = 500
    eps = 3e-15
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
    for m in range(1, max_iter + 1):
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
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_incomplete_beta(x, a, b):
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


def regularized_gamma_q(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    tiny = 1e-300
    b = x + 1.0 - s
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - s)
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
    return math.exp(log_prefix) * h


def t_two_sided_p_value(t_stat, df):
    """Two-sided p-value of Student's t distribution."""
    if df <= 0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return regularized_incomplete_beta(x, df / 2.0, 0.5)


def chi_square_sf(stat, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, stat / 2.0)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test of mean(sample) against mu.

    Returns a dict with keys "statistic", "df", "p_value", "sample_mean",
    or None if fewer than 2 observations are available.
    """
    sample = list(sample)
    n = len(sample)
    if n < 2:
        return None
    sample_mean = sum(sample) / n
    variance = sum((x - sample_mean) ** 2 for x in sample) / (n - 1)
    standard_error = math.sqrt(variance / n)
    if standard_error == 0.0:
        if sample_mean == mu:
            statistic, p_value = 0.0, 1.0
        else:
            statistic, p_value = math.copysign(math.inf, sample_mean - mu), 0.0
    else:
        statistic = (sample_mean - mu) / standard_error
        p_value = t_two_sided_p_value(statistic, n - 1)
    return {
        "statistic": statistic,
        "df": n - 1,
        "p_value": p_value,
        "sample_mean": sample_mean,
    }


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns a dict with keys "statistic", "df", "p_value", or None when the
    test is not computable (fewer than 2 categories or non-positive expectations).
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    if len(pairs) < 2:
        return None
    statistic = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    return {
        "statistic": statistic,
        "df": df,
        "p_value": chi_square_sf(statistic, df),
    }
