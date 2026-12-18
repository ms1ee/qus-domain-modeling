import math


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def sample_std(values):
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


# ----- regularized incomplete beta (for Student t p-values) ---------------
def _betacf(a, b, x):
    max_iter = 300
    eps = 3e-14
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def regularized_beta(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
             + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(ln_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def t_test_one_sample(sample, mu):
    """Two-sided one-sample t-test. Returns (t statistic, p-value)."""
    sample = list(sample)
    n = len(sample)
    if n < 2:
        return 0.0, 1.0
    m = mean(sample)
    s = sample_std(sample)
    if s == 0.0:
        diff = m - mu
        if abs(diff) < 1e-12:
            return 0.0, 1.0
        return math.copysign(math.inf, diff), 0.0
    t = (m - mu) / (s / math.sqrt(n))
    df = n - 1
    x = df / (df + t * t)
    p = regularized_beta(df / 2.0, 0.5, x)
    return t, min(1.0, max(0.0, p))


# ----- regularized incomplete gamma (for chi-square p-values) -------------
def _gamma_p_series(a, x):
    ap = a
    term = 1.0 / a
    total = term
    for _ in range(10000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_cf(a, x):
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_survival(x, df):
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if x <= 0.0:
        return 1.0
    a = df / 2.0
    half = x / 2.0
    if half < a + 1.0:
        p = 1.0 - _gamma_p_series(a, half)
    else:
        p = _gamma_q_cf(a, half)
    return min(1.0, max(0.0, p))


def chi_square_gof(observed, expected_probs):
    """Chi-square goodness-of-fit. Returns (statistic, p-value)."""
    observed = list(observed)
    expected_probs = list(expected_probs)
    total = sum(observed)
    if total == 0 or len(observed) < 2:
        return 0.0, 1.0
    stat = 0.0
    for o, p in zip(observed, expected_probs):
        e = total * p
        if e > 0:
            stat += (o - e) ** 2 / e
    return stat, chi2_survival(stat, len(observed) - 1)
