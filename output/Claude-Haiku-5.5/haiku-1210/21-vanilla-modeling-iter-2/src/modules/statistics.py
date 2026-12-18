"""Statistical helpers for the fairness report (Z-test and Chi-square test)."""

import math
from collections import Counter

SIGNIFICANCE_LEVEL = 0.05


def compute_fairness(employees: list[dict], results: dict) -> dict | None:
    """
    Compute fairness statistics.

    Z-test: mean participation points of winners vs. overall mean.
    Chi-square test: winners per department vs. expected based on department headcount.
    Returns None when there is no data to analyse.
    """
    winners = [emp for group in results.values() for emp in group]
    n = len(employees)
    m = len(winners)
    if n == 0 or m == 0:
        return None

    # --- Z-test on participation points -----------------------------------
    population_points = [float(e["score"]) for e in employees]
    mu = sum(population_points) / n
    if n > 1:
        variance = sum((x - mu) ** 2 for x in population_points) / (n - 1)
        sigma = math.sqrt(variance)
    else:
        sigma = 0.0

    winner_mean = sum(float(w["score"]) for w in winners) / m
    if sigma > 0:
        z_score = (winner_mean - mu) / (sigma / math.sqrt(m))
        z_p_value = math.erfc(abs(z_score) / math.sqrt(2.0))  # two-tailed
    else:
        z_score = 0.0
        z_p_value = 1.0

    # --- Chi-square test on department distribution ------------------------
    headcount = Counter(e["employee_id"][:2] for e in employees)
    won = Counter(w["employee_id"][:2] for w in winners)

    chi_square = 0.0
    department_rows = []
    for code in sorted(headcount):
        expected = m * headcount[code] / n
        observed = won.get(code, 0)
        if expected > 0:
            chi_square += (observed - expected) ** 2 / expected
        department_rows.append({
            "department": code,
            "headcount": headcount[code],
            "headcount_ratio": headcount[code] / n,
            "winners": observed,
            "winner_ratio": observed / m,
        })

    degrees_of_freedom = len(headcount) - 1
    chi_p_value = chi_square_survival(chi_square, degrees_of_freedom)

    consistent = z_p_value > SIGNIFICANCE_LEVEL and chi_p_value > SIGNIFICANCE_LEVEL

    return {
        "population_size": n,
        "winner_count": m,
        "population_mean": mu,
        "winner_mean": winner_mean,
        "z_score": z_score,
        "z_p_value": z_p_value,
        "department_rows": department_rows,
        "chi_square": chi_square,
        "degrees_of_freedom": degrees_of_freedom,
        "chi_p_value": chi_p_value,
        "consistent": consistent,
    }


def chi_square_survival(x: float, df: int) -> float:
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if df <= 0 or x <= 0:
        return 1.0
    return _gamma_upper_regularized(df / 2.0, x / 2.0)


def _gamma_upper_regularized(a: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x < a + 1.0:
        return 1.0 - _gamma_lower_series(a, x)
    return _gamma_upper_continued_fraction(a, x)


def _gamma_lower_series(a: float, x: float) -> float:
    term = 1.0 / a
    total = term
    ap = a
    for _ in range(10000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_upper_continued_fraction(a: float, x: float) -> float:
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
