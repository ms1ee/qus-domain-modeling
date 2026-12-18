"""Statistical tests implemented with the standard library only."""

import math


def z_test_sample_mean(sample_mean, sample_size, population_mean, population_std):
    """Two-sided one-sample Z-test for a mean with known population std.

    Returns (z, p_value).
    """
    if sample_size <= 0:
        raise ValueError("sample_size must be positive")
    if population_std <= 0:
        return 0.0, 1.0
    standard_error = population_std / math.sqrt(sample_size)
    z_value = (sample_mean - population_mean) / standard_error
    p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
    return z_value, p_value


def chi_square_test(observed, expected):
    """Pearson chi-square goodness-of-fit test.

    Returns (chi2, degrees_of_freedom, p_value).
    """
    if len(observed) != len(expected):
        raise ValueError("observed and expected must have the same length")
    chi2 = 0.0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        chi2 += (obs - exp) ** 2 / exp
    df = max(len(observed) - 1, 0)
    if df == 0:
        return chi2, 0, 1.0
    return chi2, df, chi_square_sf(chi2, df)


def chi_square_sf(x_value, df):
    """Survival function (upper tail probability) of the chi-square distribution."""
    if x_value <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x_value / 2.0)


def regularized_gamma_q(a_value, x_value):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x_value < 0 or a_value <= 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x_value == 0:
        return 1.0
    if x_value < a_value + 1.0:
        return 1.0 - _gamma_p_series(a_value, x_value)
    return _gamma_q_continued_fraction(a_value, x_value)


def _log_prefactor(a_value, x_value):
    return -x_value + a_value * math.log(x_value) - math.lgamma(a_value)


def _gamma_p_series(a_value, x_value, max_iter=1000, eps=1e-14):
    ap = a_value
    total = 1.0 / a_value
    delta = total
    for _ in range(max_iter):
        ap += 1.0
        delta *= x_value / ap
        total += delta
        if abs(delta) < abs(total) * eps:
            break
    return total * math.exp(_log_prefactor(a_value, x_value))


def _gamma_q_continued_fraction(a_value, x_value, max_iter=1000, eps=1e-14, tiny=1e-300):
    b_value = x_value + 1.0 - a_value
    c_value = 1.0 / tiny
    d_value = 1.0 / b_value
    h_value = d_value
    for i in range(1, max_iter + 1):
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
        if abs(delta - 1.0) < eps:
            break
    return math.exp(_log_prefactor(a_value, x_value)) * h_value
