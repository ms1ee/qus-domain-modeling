"""Statistical helpers implemented with the Python standard library only."""
import math
import statistics

_EPS = 3e-14
_FPMIN = 1e-300
_MAXIT = 300


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz method)."""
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
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_two_sided_p_value(t, df):
    """Two-sided p-value of Student's t distribution."""
    if math.isinf(t):
        return 0.0
    x = df / (df + t * t)
    return regularized_incomplete_beta(df / 2.0, 0.5, x)


def regularized_upper_gamma(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAXIT):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        lower = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, 1.0 - lower)
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAXIT + 1):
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


def chi_square_sf(x, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    return regularized_upper_gamma(df / 2.0, x / 2.0)


def one_sample_t_test(sample, mu):
    """Two-sided one-sample t-test of the sample mean against mu.

    Returns a dict with keys mean, statistic, df, p_value, or None if fewer than 2 values.
    """
    n = len(sample)
    if n < 2:
        return None
    sample_mean = sum(sample) / n
    sample_std = statistics.stdev(sample)
    df = n - 1
    if sample_std == 0:
        if sample_mean == mu:
            t_stat, p_value = 0.0, 1.0
        else:
            t_stat = math.inf if sample_mean > mu else -math.inf
            p_value = 0.0
    else:
        t_stat = (sample_mean - mu) / (sample_std / math.sqrt(n))
        p_value = t_two_sided_p_value(t_stat, df)
    return {"mean": sample_mean, "statistic": t_stat, "df": df, "p_value": p_value}


def chi_square_test(observed, expected):
    """Chi-square goodness-of-fit test.

    Returns a dict with keys statistic, df, p_value, min_expected.
    """
    statistic = 0.0
    categories = 0
    positive_expected = []
    for obs, exp in zip(observed, expected):
        if exp > 0:
            statistic += (obs - exp) ** 2 / exp
            categories += 1
            positive_expected.append(exp)
    df = categories - 1
    if df <= 0:
        p_value = 1.0
    else:
        p_value = chi_square_sf(statistic, df)
    min_expected = min(positive_expected) if positive_expected else 0.0
    return {"statistic": statistic, "df": df, "p_value": p_value,
            "min_expected": min_expected}
