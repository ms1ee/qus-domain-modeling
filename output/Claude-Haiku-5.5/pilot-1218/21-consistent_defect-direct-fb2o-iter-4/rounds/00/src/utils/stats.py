"""Statistical helpers: Z-test, chi-square test and p-value computation."""

import math

ALPHA = 0.05


def department_of(employee_id):
    """Department is the first 2 characters of the employee ID."""
    return str(employee_id)[:2]


def mean(values):
    return sum(values) / len(values) if values else 0.0


def sample_std(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def z_test_mean(sample, population):
    """One-sample two-sided Z-test of the sample mean against the population mean.

    Returns (z, p_value). Population std is used as the reference sigma.
    """
    n = len(sample)
    if n == 0:
        return 0.0, 1.0
    mu = mean(population)
    sigma = sample_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return z, p


def _gamma_q(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        # Series expansion for P(s, x)
        term = 1.0 / s
        total = term
        ap = s
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction (modified Lentz) for Q(s, x)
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
        if abs(delta - 1.0) < 1e-14:
            break
    return min(1.0, math.exp(log_prefix) * h)


def chi_square_sf(chi2, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return _gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_test(observed, proportions):
    """Goodness-of-fit chi-square test.

    observed: list of observed counts per category.
    proportions: expected category proportions (sum to 1).
    Returns (chi2, df, p_value).
    """
    total = sum(observed)
    chi2 = 0.0
    counted = 0
    for o, prop in zip(observed, proportions):
        expected = total * prop
        if expected > 0:
            chi2 += (o - expected) ** 2 / expected
            counted += 1
    df = max(counted - 1, 0)
    p = chi_square_sf(chi2, df) if df > 0 else 1.0
    return chi2, df, p
