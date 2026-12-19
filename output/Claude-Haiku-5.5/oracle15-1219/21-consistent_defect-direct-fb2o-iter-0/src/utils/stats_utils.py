"""Statistical helpers: Z-test, chi-square test and p-value computation (stdlib only)."""

import math


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_std(values) -> float:
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p(z: float) -> float:
    """Two-sided p-value for a standard normal statistic."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test(sample_mean: float, n: int, population_mean: float, population_std_dev: float):
    """One-sample Z-test of a sample mean against a known population mean/std.

    Returns (z, two-sided p-value).
    """
    if n <= 0:
        return 0.0, 1.0
    if population_std_dev == 0:
        if sample_mean == population_mean:
            return 0.0, 1.0
        return math.inf, 0.0
    standard_error = population_std_dev / math.sqrt(n)
    z = (sample_mean - population_mean) / standard_error
    return z, normal_two_sided_p(z)


def chi_square_statistic(observed, expected):
    """Pearson chi-square statistic and degrees of freedom.

    Returns (chi2, df) where df = (number of categories with expected > 0) - 1.
    """
    chi2 = 0.0
    categories = 0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp
            categories += 1
    df = categories - 1
    return chi2, max(df, 0)


def _gamma_upper_regularized(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return max(0.0, min(1.0, math.exp(log_prefactor) * h))


def chi2_survival(chi2: float, df: int) -> float:
    """P(X >= chi2) for a chi-square distribution with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return _gamma_upper_regularized(df / 2.0, chi2 / 2.0)
