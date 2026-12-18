"""Statistical helpers implemented with the standard library only.

Provides a two-sided Z-test for a sample mean against a known population
mean/standard deviation, and a chi-squared goodness-of-fit test.
The chi-squared p-value is computed through the regularized upper incomplete
gamma function (series / continued fraction expansions).
"""

import math

_EPS = 3e-14
_FPMIN = 1e-300
_MAX_ITER = 500


def normal_cdf(z_value):
    """Standard normal cumulative distribution function."""
    return 0.5 * math.erfc(-z_value / math.sqrt(2.0))


def regularized_upper_gamma(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        # Series expansion for the lower regularized gamma P(s, x).
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(_MAX_ITER * 10):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        return max(0.0, 1.0 - total * math.exp(log_prefix))
    # Continued fraction for Q(s, x).
    b = x + 1.0 - s
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER * 10):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(log_prefix) * h


def chi_square_sf(x_value, df):
    """Survival function (upper tail p-value) of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return regularized_upper_gamma(df / 2.0, x_value / 2.0)


def z_test_mean(sample, mu, sigma):
    """Two-sided one-sample Z-test with known population standard deviation.

    Returns (z statistic, two-sided p-value).
    """
    n = len(sample)
    if n < 1:
        raise ValueError("At least one observation is required for a Z-test.")
    mean = sum(sample) / n
    if sigma <= 0:
        if mean == mu:
            return 0.0, 1.0
        return math.inf, 0.0
    z_value = (mean - mu) / (sigma / math.sqrt(n))
    p_value = 2.0 * (1.0 - normal_cdf(abs(z_value)))
    return z_value, min(1.0, max(0.0, p_value))


def chi_square_goodness_of_fit(observed, expected):
    """Chi-squared goodness-of-fit test.

    Returns (chi-squared statistic, degrees of freedom, p-value).
    Categories with non-positive expected counts are ignored.
    """
    chi2 = 0.0
    valid = 0
    for obs, exp in zip(observed, expected):
        if exp <= 0:
            continue
        chi2 += (obs - exp) ** 2 / exp
        valid += 1
    df = valid - 1
    if df < 1:
        return chi2, 0, 1.0
    return chi2, df, chi_square_sf(chi2, df)
