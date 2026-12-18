"""Statistical helpers: Z-test for means and chi-square goodness-of-fit test."""

import math


def mean(values) -> float:
    """Arithmetic mean; returns 0.0 for an empty sequence."""
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def population_std(values) -> float:
    """Population standard deviation; returns 0.0 for an empty sequence."""
    values = list(values)
    if not values:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def normal_two_sided_p(z: float) -> float:
    """Two-sided p-value for a standard normal statistic."""
    if math.isinf(z):
        return 0.0
    return math.erfc(abs(z) / math.sqrt(2.0))


def z_test_mean(sample, population) -> dict:
    """Z-test comparing the sample mean against the population mean.

    The population standard deviation is treated as known.
    Returns a dict with keys: z, p_value, n, sample_mean, population_mean.
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or not population:
        return {
            "z": None,
            "p_value": None,
            "n": n,
            "sample_mean": mean(sample),
            "population_mean": mean(population),
        }

    mu = mean(population)
    sigma = population_std(population)
    x_bar = mean(sample)

    if sigma == 0:
        if x_bar == mu:
            z, p = 0.0, 1.0
        else:
            z, p = math.inf, 0.0
    else:
        z = (x_bar - mu) / (sigma / math.sqrt(n))
        p = normal_two_sided_p(z)

    return {
        "z": z,
        "p_value": p,
        "n": n,
        "sample_mean": x_bar,
        "population_mean": mu,
    }


def _gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction for Q(a, x) (modified Lentz method)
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
        if abs(delta - 1.0) < 1e-15:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_sf(x: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return _gamma_q(df / 2.0, x / 2.0)


def chi_square_test(observed: dict, expected: dict) -> dict:
    """Chi-square goodness-of-fit test.

    observed: mapping category -> observed count
    expected: mapping category -> expected count (categories with expected <= 0 are skipped)
    Returns a dict with keys: chi2, df, p_value.
    """
    chi2 = 0.0
    categories = 0
    for category, exp in expected.items():
        if exp <= 0:
            continue
        obs = observed.get(category, 0)
        chi2 += (obs - exp) ** 2 / exp
        categories += 1
    df = categories - 1
    if df <= 0:
        return {"chi2": chi2, "df": 0, "p_value": 1.0}
    return {"chi2": chi2, "df": df, "p_value": chi_square_sf(chi2, df)}
