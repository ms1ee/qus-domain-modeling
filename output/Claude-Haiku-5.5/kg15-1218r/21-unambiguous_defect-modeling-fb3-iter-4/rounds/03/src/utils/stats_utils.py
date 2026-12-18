"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def sample_variance(values):
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return sum((v - m) ** 2 for v in values) / (n - 1)


def population_std(values):
    values = list(values)
    n = len(values)
    if n == 0:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / n)


def normal_two_sided_p(z_value):
    """Two-sided p-value of the standard normal distribution."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_mean(sample, population_mean, population_sigma):
    """Two-sided one-sample Z-test. Returns (z, p) or None if not applicable."""
    sample = list(sample)
    n = len(sample)
    if n < 1 or population_sigma <= 0.0:
        return None
    z_value = (mean(sample) - population_mean) / (population_sigma / math.sqrt(n))
    return z_value, normal_two_sided_p(z_value)


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Lentz's method)."""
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


def regularized_incomplete_beta(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    ln_front = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                + a * math.log(x) + b * math.log(1.0 - x))
    front = math.exp(ln_front)
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0.0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return 1.0 - p
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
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
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def chi_square_survival(statistic, df):
    """Upper-tail probability of the chi-square distribution."""
    return regularized_gamma_q(df / 2.0, statistic / 2.0)


def chi_square_goodness_of_fit(observed, expected):
    """Return (chi2, df, p-value) or None when the test is not applicable."""
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    k = len(pairs)
    if k < 2:
        return None
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = k - 1
    return chi2, df, chi_square_survival(chi2, df)
