"""Fairness analysis: Z-test on participation points and chi-square test on departments."""

import math
from collections import Counter
from dataclasses import dataclass, field

from modules.employee_list import department_of


SIGNIFICANCE_LEVEL = 0.05


@dataclass
class FairnessResult:
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    z_statistic: float
    z_p_value: float
    chi_square_statistic: float
    chi_square_p_value: float
    degrees_of_freedom: int
    consistent_with_randomness: bool
    department_rows: list = field(default_factory=list)


def unique_winners(results):
    """Return winners across all prizes, counting each employee once."""
    seen = {}
    for winners in results.values():
        for winner in winners:
            seen.setdefault(winner["employee_id"], winner)
    return list(seen.values())


def _gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_p_series(a, x)
    return _gamma_q_continued_fraction(a, x)


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(10000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-14:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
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


def chi_square_p_value(statistic, degrees_of_freedom):
    """Upper-tail p-value of the chi-square distribution."""
    if degrees_of_freedom <= 0:
        return 1.0
    return min(1.0, max(0.0, _gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)))


def normal_two_sided_p_value(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


class FairnessAnalyzer:
    """Computes the fairness report for a completed lottery."""

    def analyze(self, employees, results):
        winners = unique_winners(results or {})
        total = len(employees)
        all_points = [employee["score"] for employee in employees]
        overall_mean = sum(all_points) / total if total else 0.0
        winner_count = len(winners)

        if winner_count == 0 or total == 0:
            return FairnessResult(
                winner_count=0,
                winner_mean_points=0.0,
                overall_mean_points=overall_mean,
                z_statistic=0.0,
                z_p_value=1.0,
                chi_square_statistic=0.0,
                chi_square_p_value=1.0,
                degrees_of_freedom=0,
                consistent_with_randomness=False,
                department_rows=[],
            )

        # Z-test: mean participation points of winners vs overall mean.
        winner_mean = sum(winner["score"] for winner in winners) / winner_count
        mean_sq = sum((value - overall_mean) ** 2 for value in all_points) / total
        sigma = math.sqrt(mean_sq)
        if sigma > 0:
            z_statistic = (winner_mean - overall_mean) / (sigma / math.sqrt(winner_count))
            z_p = normal_two_sided_p_value(z_statistic)
        else:
            z_statistic = 0.0
            z_p = 1.0

        # Chi-square test: department winner counts vs department proportions.
        population = Counter(department_of(employee["employee_id"]) for employee in employees)
        winner_counts = Counter(department_of(winner["employee_id"]) for winner in winners)
        chi_square = 0.0
        rows = []
        for dept in sorted(population):
            share = population[dept] / total
            expected = winner_count * share
            observed = winner_counts.get(dept, 0)
            if expected > 0:
                chi_square += (observed - expected) ** 2 / expected
            rows.append({
                "department": dept,
                "population_share": share,
                "winner_share": observed / winner_count,
                "observed": observed,
                "expected": expected,
            })
        degrees = len(population) - 1
        chi_p = chi_square_p_value(chi_square, degrees)

        consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL

        return FairnessResult(
            winner_count=winner_count,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            z_statistic=z_statistic,
            z_p_value=z_p,
            chi_square_statistic=chi_square,
            chi_square_p_value=chi_p,
            degrees_of_freedom=degrees,
            consistent_with_randomness=consistent,
            department_rows=rows,
        )
