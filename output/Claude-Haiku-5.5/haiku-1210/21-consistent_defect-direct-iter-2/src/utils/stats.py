"""Statistical helpers implemented with the standard library."""

import math


def mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def sample_std(values) -> float:
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def z_test_mean(sample, population) -> tuple:
    """Two-sided one-sample Z-test of the sample mean against the population mean.

    Returns (z, p_value). The population standard deviation is estimated from
    the population sample.
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return 0.0, 1.0

    mu = mean(population)
    sigma = sample_std(population)
    if sigma == 0:
        return 0.0, 1.0

    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2))
    return z, p_value


def chi_square_test(observed, expected) -> tuple:
    """Pearson chi-square goodness-of-fit test.

    Returns (chi2, p_value, degrees_of_freedom).
    """
    observed = list(observed)
    expected = list(expected)
    df = len(observed) - 1

    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp > 0:
            chi2 += (obs - exp) ** 2 / exp

    if df <= 0:
        return chi2, 1.0, 0

    p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, p_value, df


def regularized_gamma_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma function Q(a, x)."""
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
        return max(0.0, min(1.0, 1.0 - p))

    # Continued fraction for Q(a, x) (modified Lentz's method)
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
    return max(0.0, min(1.0, q))
