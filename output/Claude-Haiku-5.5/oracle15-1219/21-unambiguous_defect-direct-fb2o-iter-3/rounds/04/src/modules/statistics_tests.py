import math


def normal_two_sided_p(z_value):
    """Two-sided p-value for a standard normal statistic."""
    if math.isinf(z_value):
        return 0.0
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def z_test_mean(sample_mean, population_mean, population_std, n):
    """
    Two-sided one-sample Z-test of a sample mean against a population mean
    with known (population) standard deviation.
    Returns (z, p_value).
    """
    if n <= 0:
        raise ValueError("sample size must be positive")
    standard_error = population_std / math.sqrt(n)
    if standard_error == 0.0:
        if sample_mean == population_mean:
            return 0.0, 1.0
        z_value = math.inf if sample_mean > population_mean else -math.inf
        return z_value, 0.0
    z_value = (sample_mean - population_mean) / standard_error
    return z_value, normal_two_sided_p(z_value)


def _gammacf_q(a, x):
    """Continued fraction for the regularized upper incomplete gamma Q(a, x)."""
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 3e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, 1.0 - p)
    return _gammacf_q(a, x)


def chi_square_gof_test(observed, expected):
    """Chi-squared goodness-of-fit test. Returns (chi2, df, p_value)."""
    chi2 = 0.0
    for o, e in zip(observed, expected):
        if e > 0:
            chi2 += (o - e) ** 2 / e
    df = len(observed) - 1
    if df <= 0:
        return chi2, 0, 1.0
    p_value = regularized_gamma_q(df / 2.0, chi2 / 2.0)
    return chi2, df, p_value
