"""Statistical helpers implemented with the standard library only."""

import math


def mean(values):
    """Arithmetic mean of a non-empty sequence."""
    values = list(values)
    return sum(values) / len(values)


def population_std(values):
    """Population standard deviation of a non-empty sequence."""
    values = list(values)
    m = sum(values) / len(values)
    return math.sqrt(sum((x - m) ** 2 for x in values) / len(values))


def _gamma_q(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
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
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(log_prefix) * h


def chi_square_sf(stat, df):
    """Upper-tail p-value of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _gamma_q(df / 2.0, stat / 2.0)


def z_test_mean(sample, mu, sigma):
    """Two-sided one-sample Z-test of mean(sample) against mu with known population sigma.

    Z = (sample_mean - mu) / (sigma / sqrt(n)); p = 2 * (1 - Phi(|Z|)).
    Returns a dict with keys "statistic", "p_value", "sample_mean", "n", "sigma",
    or None if the sample is empty.
    """
    sample = list(sample)
    n = len(sample)
    if n == 0:
        return None
    sample_mean = sum(sample) / n
    if sigma <= 0.0:
        if sample_mean == mu:
            statistic, p_value = 0.0, 1.0
        else:
            statistic, p_value = math.copysign(math.inf, sample_mean - mu), 0.0
    else:
        standard_error = sigma / math.sqrt(n)
        statistic = (sample_mean - mu) / standard_error
        p_value = math.erfc(abs(statistic) / math.sqrt(2.0))
    return {
        "statistic": statistic,
        "p_value": p_value,
        "sample_mean": sample_mean,
        "n": n,
        "sigma": sigma,
    }


def chi_square_test(observed, expected):
    """Chi-squared goodness-of-fit test.

    Returns a dict with keys "statistic", "df", "p_value", or None when the
    test is not computable (fewer than 2 categories with positive expectation).
    """
    pairs = [(o, e) for o, e in zip(observed, expected) if e > 0]
    if len(pairs) < 2:
        return None
    statistic = sum((o - e) ** 2 / e for o, e in pairs)
    df = len(pairs) - 1
    return {
        "statistic": statistic,
        "df": df,
        "p_value": chi_square_sf(statistic, df),
    }
