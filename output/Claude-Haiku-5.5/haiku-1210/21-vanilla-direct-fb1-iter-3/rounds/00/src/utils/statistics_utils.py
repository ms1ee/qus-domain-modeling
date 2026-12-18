"""Statistical helpers implemented with the standard library only."""

import math

_EPS = 1e-12
_FPMIN = 1e-300
_MAX_ITER = 1000


def two_sided_p_from_z(z):
    """Return the two-sided p-value of a standard normal z statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(_MAX_ITER):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * _EPS:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x).
    b = x + 1.0 - a
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER):
        an = -i * (i - a)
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
    q = math.exp(-x + a * math.log(x) - gln) * h
    return max(0.0, min(1.0, q))


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    return regularized_gamma_q(df / 2.0, x / 2.0)


def z_test_mean(sample, population):
    """
    One-sample Z-test of the sample mean against the population mean.
    The population standard deviation is used as the known sigma.
    Returns a dict or None if the test is not applicable.
    """
    n = len(sample)
    if n == 0 or len(population) < 2:
        return None
    mu = sum(population) / len(population)
    variance = sum((x - mu) ** 2 for x in population) / len(population)
    sigma = math.sqrt(variance)
    if sigma == 0:
        return None
    xbar = sum(sample) / n
    z = (xbar - mu) / (sigma / math.sqrt(n))
    return {
        "z": z,
        "p": two_sided_p_from_z(z),
        "sample_mean": xbar,
        "population_mean": mu,
        "sigma": sigma,
    }


def chi_square_test(observed, expected):
    """
    Pearson chi-square goodness-of-fit test.
    Returns a dict with chi2, df and p, or None if not applicable.
    """
    if len(observed) != len(expected) or len(observed) < 2:
        return None
    if any(e <= 0 for e in expected):
        return None
    chi2 = sum((o - e) ** 2 / e for o, e in zip(observed, expected))
    df = len(observed) - 1
    return {"chi2": chi2, "df": df, "p": chi_square_sf(chi2, df)}
