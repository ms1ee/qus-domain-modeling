"""Statistical helpers for the fairness report (Z-test and chi-square test)."""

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


def z_test_mean(sample, population):
    """Z-test comparing the sample mean with the population mean.

    z = (sample_mean - population_mean) / (population_std / sqrt(n))
    Two-sided p-value = 2 * (1 - Phi(|z|)) = erfc(|z| / sqrt(2)).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    sample_mean = mean(sample)
    population_mean = mean(population)
    sigma = population_std(population)

    if n == 0 or not population or sigma == 0:
        z = 0.0
    else:
        z = (sample_mean - population_mean) / (sigma / math.sqrt(n))

    p_value = math.erfc(abs(z) / math.sqrt(2))
    return {
        "sample_size": n,
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "z": z,
        "p_value": p_value,
    }


def chi_square_test(observed, expected):
    """Pearson chi-square goodness-of-fit test.

    observed/expected: dict category -> count. Categories with expected == 0 are skipped.
    Returns dict with chi2, df and p_value.
    """
    categories = [k for k, e in expected.items() if e > 0]
    chi2 = 0.0
    for key in categories:
        chi2 += (observed.get(key, 0) - expected[key]) ** 2 / expected[key]
    df = len(categories) - 1
    p_value = chi2_survival(chi2, df) if df > 0 else 1.0
    return {"chi2": chi2, "df": df, "p_value": p_value}


def chi2_survival(x, df):
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return _gammainc_upper_regularized(df / 2.0, x / 2.0)


def _gammainc_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_gamma_a = math.lgamma(a)

    if x < a + 1.0:
        # Series expansion for lower regularized gamma P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - log_gamma_a)
        return max(0.0, min(1.0, 1.0 - p))

    # Continued fraction (Lentz) for Q(a, x)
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
    q = math.exp(-x + a * math.log(x) - log_gamma_a) * h
    return max(0.0, min(1.0, q))
