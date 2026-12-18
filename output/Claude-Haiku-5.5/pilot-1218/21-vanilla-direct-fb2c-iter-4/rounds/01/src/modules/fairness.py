"""Statistical helpers for the fairness report (Z-test and chi-square test)."""

import math
import statistics


def normal_two_sided_p(z_value):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_mean(sample_values, population_values):
    """
    Z-test comparing the mean of a sample against the population mean,
    using the population standard deviation as the known sigma.
    Returns a dict or None if the test cannot be computed.
    """
    if not sample_values or len(population_values) < 2:
        return None
    population_mean = statistics.fmean(population_values)
    population_std = statistics.pstdev(population_values)
    if population_std == 0:
        return None
    sample_mean = statistics.fmean(sample_values)
    n = len(sample_values)
    z_value = (sample_mean - population_mean) / (population_std / math.sqrt(n))
    return {
        "sample_mean": sample_mean,
        "population_mean": population_mean,
        "z": z_value,
        "p_value": normal_two_sided_p(z_value),
    }


def chi_square_statistic(observed, expected):
    """Pearson chi-square statistic over categories with positive expected counts."""
    total = 0.0
    for category, expected_count in expected.items():
        if expected_count > 0:
            diff = observed.get(category, 0) - expected_count
            total += diff * diff / expected_count
    return total


def chi_square_test(observed, expected):
    """
    Chi-square goodness-of-fit test.
    Returns dict with keys chi2, df, p_value, or None if not computable.
    """
    categories = [c for c, value in expected.items() if value > 0]
    df = len(categories) - 1
    if df < 1:
        return None
    chi2 = chi_square_statistic(observed, expected)
    return {
        "chi2": chi2,
        "df": df,
        "p_value": chi_square_sf(chi2, df),
    }


def chi_square_sf(x_value, df):
    """Survival function (upper tail p-value) of the chi-square distribution."""
    if x_value <= 0:
        return 1.0
    return _gamma_q(df / 2.0, x_value / 2.0)


def _gamma_q(a_param, x_value):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a_param <= 0:
        raise ValueError("a must be positive")
    if x_value <= 0:
        return 1.0
    if x_value < a_param + 1.0:
        return 1.0 - _gamma_p_series(a_param, x_value)
    return _gamma_q_continued_fraction(a_param, x_value)


def _gamma_p_series(a_param, x_value):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    term = 1.0 / a_param
    total = term
    ap = a_param
    for _ in range(10000):
        ap += 1.0
        term *= x_value / ap
        total += term
        if abs(term) < abs(total) * 1e-14:
            break
    log_prefactor = -x_value + a_param * math.log(x_value) - math.lgamma(a_param)
    return total * math.exp(log_prefactor)


def _gamma_q_continued_fraction(a_param, x_value):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (Lentz)."""
    tiny = 1e-300
    b_val = x_value + 1.0 - a_param
    c_val = 1.0 / tiny
    d_val = 1.0 / b_val
    h_val = d_val
    for i in range(1, 10000):
        an = -i * (i - a_param)
        b_val += 2.0
        d_val = an * d_val + b_val
        if abs(d_val) < tiny:
            d_val = tiny
        c_val = b_val + an / c_val
        if abs(c_val) < tiny:
            c_val = tiny
        d_val = 1.0 / d_val
        delta = d_val * c_val
        h_val *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    log_prefactor = -x_value + a_param * math.log(x_value) - math.lgamma(a_param)
    return math.exp(log_prefactor) * h_val
