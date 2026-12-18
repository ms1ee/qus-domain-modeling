"""Statistical helpers: Z-test, chi-square test and p-value computation."""

import math
import statistics


def mean(values):
    if not values:
        return 0.0
    return sum(values) / len(values)


def normal_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def z_test(sample, population):
    """Two-tailed one-sample Z-test of the sample mean against the population.

    The standard deviation of the population is estimated with the sample
    standard deviation (n - 1 denominator).
    Returns (z_score, p_value). Degenerate inputs return (0.0, 1.0).
    """
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    mu = mean(population)
    sigma = statistics.stdev(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p = 2.0 * (1.0 - normal_cdf(abs(z)))
    return z, min(max(p, 0.0), 1.0)


def chi_square_test(observed, expected):
    """Pearson chi-square goodness-of-fit test.

    Returns (chi_square, p_value, degrees_of_freedom).
    Cells with non-positive expected counts are ignored.
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    chi2 = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    if df <= 0:
        return chi2, 1.0, 0
    p = chi_square_survival(chi2, df)
    return chi2, p, df


def chi_square_survival(x, df):
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    return _regularized_gamma_q(df / 2.0, x / 2.0)


def _regularized_gamma_q(a, x):
    """Regularised upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return min(max(1.0 - p, 0.0), 1.0)
    # Continued fraction (modified Lentz) for Q(a, x).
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
    q = math.exp(log_prefix) * h
    return min(max(q, 0.0), 1.0)
