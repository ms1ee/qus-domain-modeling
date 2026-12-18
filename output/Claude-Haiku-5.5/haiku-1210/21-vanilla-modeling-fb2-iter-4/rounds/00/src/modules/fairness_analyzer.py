"""Fairness statistics: Z-test on points and chi-square on departments."""

import math
import statistics
from collections import Counter
from dataclasses import dataclass, field

from utils.stats import chi_square_survival_probability, normal_two_sided_p_value

SIGNIFICANCE_LEVEL = 0.05


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    proportion: float
    winners: int
    expected: float


@dataclass
class FairnessReport:
    winner_mean_points: float
    overall_mean_points: float
    z_test_p_value: float
    chi_square_value: float
    chi_square_p_value: float
    statistically_consistent_with_randomness: bool
    winner_count: int = 0
    department_rows: list = field(default_factory=list)


def _department_of(employee):
    return employee["employee_id"][:2]


class FairnessAnalyzer:
    """Computes the fairness report for a completed draw."""

    def analyze(self, employees, results):
        total = len(employees)
        if total == 0:
            return FairnessReport(0.0, 0.0, 1.0, 0.0, 1.0, True, 0, [])

        scores = [e["score"] for e in employees]
        overall_mean = statistics.fmean(scores)
        winners = self._unique_winners(results)
        n = len(winners)

        # Z-test: winners' mean points vs overall mean.
        if n == 0:
            winner_mean = 0.0
            z_p = 1.0
        else:
            winner_mean = statistics.fmean(w["score"] for w in winners)
            sigma = statistics.stdev(scores) if total > 1 else 0.0
            if sigma == 0:
                z_p = 1.0
            else:
                z = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
                z_p = normal_two_sided_p_value(z)

        # Chi-square: winners per department vs department proportions.
        headcount = Counter(_department_of(e) for e in employees)
        win_counts = Counter(_department_of(w) for w in winners)
        chi_value = 0.0
        cells = 0
        rows = []
        for code in sorted(headcount):
            proportion = headcount[code] / total
            expected = n * proportion
            observed = win_counts.get(code, 0)
            rows.append(
                DepartmentRow(code, headcount[code], proportion, observed, expected)
            )
            if expected > 0:
                chi_value += (observed - expected) ** 2 / expected
                cells += 1

        df = cells - 1
        if n == 0 or df < 1:
            chi_value = 0.0
            chi_p = 1.0
        else:
            chi_p = chi_square_survival_probability(chi_value, df)

        consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
        return FairnessReport(
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            z_test_p_value=z_p,
            chi_square_value=chi_value,
            chi_square_p_value=chi_p,
            statistically_consistent_with_randomness=consistent,
            winner_count=n,
            department_rows=rows,
        )

    @staticmethod
    def _unique_winners(results):
        seen = {}
        for winners in (results or {}).values():
            for winner in winners:
                seen.setdefault(winner["employee_id"], winner)
        return list(seen.values())
