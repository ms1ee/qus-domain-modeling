"""Fairness analysis: winners' mean participation points (Z-test) and department-wise
winner distribution (Chi-squared goodness-of-fit test)."""

import datetime
import math
from dataclasses import dataclass

from utils.statistics_utils import chi_square_goodness_of_fit

SIGNIFICANCE_LEVEL = 0.05


@dataclass
class DepartmentStatistic:
    code: str
    headcount: int
    proportion: float
    winner_count: int
    winner_ratio: float
    expected_winners: float


@dataclass
class FairnessReport:
    total_winners: int
    winner_mean_points: float
    overall_mean_points: float
    population_std_points: float
    z_statistic: float
    z_p_value: float
    chi_square_statistic: float
    chi_square_df: int
    chi_square_p_value: float
    department_statistics: list
    is_reasonable: bool
    marking: str
    generated_at: datetime.datetime


def _mean(values):
    values = list(values)
    if not values:
        return 0.0
    return sum(values) / len(values)


def _population_std(values):
    values = list(values)
    if not values:
        return 0.0
    m = _mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))


def z_test(sample, mu, sigma):
    """Two-sided one-sample Z-test of H0: mean == mu with known (population) sigma.

    Returns (z_statistic, two_sided_p_value)."""
    n = len(sample)
    if n == 0:
        return 0.0, 1.0
    m = _mean(sample)
    if sigma <= 0:
        if m == mu:
            return 0.0, 1.0
        return (math.inf if m > mu else -math.inf), 0.0
    z = (m - mu) / (sigma / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2.0))
    return z, min(1.0, max(0.0, p))


class FairnessAnalyzer:
    """Compares winners with the population.

    - Z-test: winners' mean participation points vs overall mean (population sigma).
    - Chi-squared goodness-of-fit test: winners per department vs department headcount proportions.
    The result is marked PASS (reasonable) when both p-values are at least the significance level.
    """

    def __init__(self, significance_level=SIGNIFICANCE_LEVEL):
        self._alpha = significance_level

    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    @staticmethod
    def unique_winners(winners):
        seen = set()
        unique = []
        for winner in winners:
            if winner["employee_id"] not in seen:
                seen.add(winner["employee_id"])
                unique.append(winner)
        return unique

    def analyze(self, employees, winners):
        if not employees:
            raise ValueError("Employee list is empty; fairness cannot be evaluated.")

        unique = self.unique_winners(winners)
        total_people = len(employees)
        total_winners = len(unique)

        overall_mean = _mean(e["score"] for e in employees)
        sigma = _population_std(e["score"] for e in employees)
        winner_scores = [w["score"] for w in unique]
        winner_mean = _mean(winner_scores)
        z_stat, z_p = z_test(winner_scores, overall_mean, sigma)

        headcounts = {}
        for employee in employees:
            code = self.department_code(employee["employee_id"])
            headcounts[code] = headcounts.get(code, 0) + 1

        winner_counts = {}
        for winner in unique:
            code = self.department_code(winner["employee_id"])
            winner_counts[code] = winner_counts.get(code, 0) + 1

        department_statistics = []
        observed = []
        expected = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            proportion = headcount / total_people
            count = winner_counts.get(code, 0)
            expected_count = total_winners * proportion
            ratio = count / total_winners if total_winners else 0.0
            department_statistics.append(DepartmentStatistic(
                code=code,
                headcount=headcount,
                proportion=proportion,
                winner_count=count,
                winner_ratio=ratio,
                expected_winners=expected_count,
            ))
            observed.append(count)
            expected.append(expected_count)

        chi_stat, chi_p, chi_df = chi_square_goodness_of_fit(observed, expected)

        is_reasonable = z_p >= self._alpha and chi_p >= self._alpha
        marking = "PASS" if is_reasonable else "FAIL"

        return FairnessReport(
            total_winners=total_winners,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            population_std_points=sigma,
            z_statistic=z_stat,
            z_p_value=z_p,
            chi_square_statistic=chi_stat,
            chi_square_df=chi_df,
            chi_square_p_value=chi_p,
            department_statistics=department_statistics,
            is_reasonable=is_reasonable,
            marking=marking,
            generated_at=datetime.datetime.now(),
        )
