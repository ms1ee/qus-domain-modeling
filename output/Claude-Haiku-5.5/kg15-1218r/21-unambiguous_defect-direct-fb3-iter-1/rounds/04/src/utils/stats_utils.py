"""Statistical helpers implemented with the standard library only."""
import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def mean(values):
    values = list(values)
    if not values:
        raise ValueError("mean() of an empty sequence")
    return sum(values) / len(values)


def sample_std(values):
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)


def population_std(values):
    values = list(values)
    if not values:
        raise ValueError("population_std() of an empty sequence")
    m = mean(values)
    variance = sum((v - m) ** 2 for v in values) / len(values)
    return math.sqrt(variance)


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
        return bt * _beta_continued_fraction(a, b, x) / a
    return 1.0 - bt * _beta_continued_fraction(b, a, 1.0 - x) / b


def regularized_gamma_q(a, x):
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
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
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


def two_sided_t_p_value(t_stat, df):
    x = df / (df + t_stat * t_stat)
    return regularized_incomplete_beta(x, df / 2.0, 0.5)


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    if x <= 0.0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def normal_two_sided_p(z_stat):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z_stat) / math.sqrt(2.0))


def z_test_mean(sample_mean, population_mean, population_std_dev, n):
    """Two-sided one-sample Z-test of a sample mean against a known population mean and std.

    Returns None if n < 1.
    """
    if n < 1:
        return None
    if population_std_dev == 0.0:
        if sample_mean == population_mean:
            z_stat = 0.0
        else:
            z_stat = math.copysign(math.inf, sample_mean - population_mean)
    else:
        z_stat = (sample_mean - population_mean) / (population_std_dev / math.sqrt(n))
    return {"z": z_stat, "p_value": normal_two_sided_p(z_stat), "n": n}


def one_sample_t_test(sample, mu=0.0):
    """Two-sided one-sample t-test. Returns None if fewer than 2 observations."""
    sample = list(sample)
    n = len(sample)
    if n < 2:
        return None
    m = mean(sample)
    s = sample_std(sample)
    df = n - 1
    if s == 0.0:
        if m == mu:
            t_stat, p_value = 0.0, 1.0
        else:
            t_stat = math.copysign(math.inf, m - mu)
            p_value = 0.0
    else:
        t_stat = (m - mu) / (s / math.sqrt(n))
        p_value = two_sided_t_p_value(t_stat, df)
    return {"t": t_stat, "df": df, "p_value": p_value, "mean": m, "std": s}


def chi_square_test(observed, expected):
    """Chi-squared goodness-of-fit test. Returns None if fewer than 2 usable categories."""
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    k = len(pairs)
    if k < 2:
        return None
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = k - 1
    return {"chi2": chi2, "df": df, "p_value": chi_square_sf(chi2, df)}
