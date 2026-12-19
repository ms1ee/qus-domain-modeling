"""Statistical helpers implemented with the standard library only."""
import math


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_std(values):
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test_p_value(sample, population):
    """One-sample two-sided Z-test of the sample mean against the population.

    Returns (z, p_value). Degenerate cases return (0.0, 1.0).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return 0.0, 1.0
    mu = mean(population)
    sigma = population_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return z, p_value


def _gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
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
        return max(0.0, 1.0 - p)
    # Continued fraction (Lentz's method) for Q(a, x)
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
    return min(1.0, math.exp(log_prefix) * h)


def chi_square_sf(chi2, df):
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return _gamma_q(df / 2.0, chi2 / 2.0)


def chi_square_test(observed, expected):
    """Goodness-of-fit chi-square test.

    observed/expected: dict mapping category -> count.
    Returns (chi2_value, degrees_of_freedom, p_value).
    """
    chi2 = 0.0
    categories = [k for k, e in expected.items() if e > 0]
    for key in categories:
        e = expected[key]
        o = observed.get(key, 0)
        chi2 += (o - e) ** 2 / e
    df = max(len(categories) - 1, 0)
    if df == 0:
        return chi2, 0, 1.0
    return chi2, df, chi_square_sf(chi2, df)
