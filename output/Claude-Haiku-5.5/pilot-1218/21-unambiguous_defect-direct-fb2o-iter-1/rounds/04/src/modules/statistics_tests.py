"""Statistical tests used by the fairness report (standard library only)."""

import math


def normal_two_sided_p(z_value):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def mean_z_test(sample_values, population_values):
    """One-sample z-test comparing a sample mean with the population mean.

    The population standard deviation is used for the standard error.
    Returns a dict with sample_mean, population_mean, z, p_value,
    or None when the test cannot be computed.
    """
    n = len(sample_values)
    if n < 2 or not population_values:
        return None
    population_mean = sum(population_values) / len(population_values)
    mean_sq = sum((v - population_mean) ** 2 for v in population_values) / len(population_values)
    sigma = math.sqrt(mean_sq)
    sample_mean = sum(sample_values) / n
    if sigma == 0:
        z_value = 0.0
        p_value = 1.0 if math.isclose(sample_mean, population_mean) else 0.0
    else:
        standard_error = sigma / math.sqrt(n)
        z_value = (sample_mean - population_mean) / standard_error
        p_value = normal_two_sided_p(z_value)
    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "z": z_value,
        "p_value": p_value,
        "n": n,
    }


def chi_square_test(observed_counts, expected_proportions):
    """Goodness-of-fit chi-square test.

    observed_counts: dict category -> observed count
    expected_proportions: dict category -> expected proportion (sums to 1)
    Returns a dict with chi2, df, p_value, total, min_expected, small_expected
    or None when the test cannot be computed.
    """
    total = sum(observed_counts.values())
    if total == 0:
        return None
    chi_sq = 0.0
    categories = 0
    expected_values = []
    for category, proportion in expected_proportions.items():
        if proportion <= 0:
            continue
        expected = total * proportion
        observed = observed_counts.get(category, 0)
        chi_sq += (observed - expected) ** 2 / expected
        expected_values.append(expected)
        categories += 1
    df = categories - 1
    if df < 1:
        return None
    p_value = chi2_survival(chi_sq, df)
    min_expected = min(expected_values) if expected_values else 0.0
    return {
        "chi2": chi_sq,
        "df": df,
        "p_value": p_value,
        "total": total,
        "min_expected": min_expected,
        "small_expected": min_expected < 5,
    }


def chi2_survival(x_value, df):
    """Survival function (upper tail) of the chi-square distribution."""
    if x_value <= 0:
        return 1.0
    return regularized_gamma_upper(df / 2.0, x_value / 2.0)


def regularized_gamma_upper(a_value, x_value):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x_value <= 0:
        return 1.0
    log_prefix = -x_value + a_value * math.log(x_value) - math.lgamma(a_value)
    if x_value < a_value + 1.0:
        # Series expansion for the lower regularized gamma P(a, x)
        term = 1.0 / a_value
        total = term
        ap = a_value
        for _ in range(10000):
            ap += 1.0
            term *= x_value / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        lower = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - lower))
    # Continued fraction (modified Lentz) for Q(a, x)
    tiny = 1e-300
    b_value = x_value + 1.0 - a_value
    c_value = 1.0 / tiny
    d_value = 1.0 / b_value
    h_value = d_value
    for i in range(1, 10000):
        an = -i * (i - a_value)
        b_value += 2.0
        d_value = an * d_value + b_value
        if abs(d_value) < tiny:
            d_value = tiny
        c_value = b_value + an / c_value
        if abs(c_value) < tiny:
            c_value = tiny
        d_value = 1.0 / d_value
        delta = d_value * c_value
        h_value *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h_value))
