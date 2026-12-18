"""Statistical helpers: Z-test for means, chi-square goodness-of-fit test, and department helpers."""

import math


def department_of(employee_id) -> str:
    """Department code is the first 2 digits (characters) of the employee ID."""
    return str(employee_id).strip()[:2]


def mean(values) -> float:
    """Arithmetic mean of an iterable of numbers."""
    values = list(values)
    if not values:
        raise ValueError("mean() requires at least one value")
    return sum(values) / len(values)


def sample_std(values) -> float:
    """Sample standard deviation (n - 1 denominator)."""
    values = list(values)
    n = len(values)
    if n < 2:
        return 0.0
    m = mean(values)
    return math.sqrt(sum((x - m) ** 2 for x in values) / (n - 1))


def z_test_mean(sample, population):
    """Two-sided Z-test comparing the sample mean with the population mean.

    Returns (z, p_value). Degenerate cases return (0.0, 1.0).
    """
    sample = list(sample)
    population = list(population)
    n = len(sample)
    if n == 0 or len(population) < 2:
        return 0.0, 1.0
    mu = mean(population)
    sigma = sample_std(population)
    if sigma == 0:
        return 0.0, 1.0
    z = (mean(sample) - mu) / (sigma / math.sqrt(n))
    p_value = math.erfc(abs(z) / math.sqrt(2.0))
    return z, min(1.0, max(0.0, p_value))


def _gamma_series(a: float, x: float) -> float:
    """Regularized lower incomplete gamma P(a, x) via series expansion (x < a + 1)."""
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a: float, x: float) -> float:
    """Regularized upper incomplete gamma Q(a, x) via continued fraction (x >= a + 1)."""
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
        if abs(delta - 1.0) < 3e-16:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def regularized_gamma_q(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_cf(a, x)


def chi_square_survival(chi2: float, df: int) -> float:
    """P(X >= chi2) for a chi-square distribution with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return min(1.0, max(0.0, regularized_gamma_q(df / 2.0, chi2 / 2.0)))


def chi_square_test(observed: dict, expected: dict):
    """Chi-square goodness-of-fit test.

    observed: category -> observed count
    expected: category -> expected count
    Returns (chi2, degrees_of_freedom, p_value).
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
        return chi2, 0, 1.0
    return chi2, df, chi_square_survival(chi2, df)
