"""Statistical fairness analysis: Z-test and department ratios."""

import math
import statistics
from collections import Counter

from modules.employee_list import department_of


class FairnessAnalyzer:
    """Computes fairness statistics for a lottery draw."""

    def analyze(self, employees: list, winners: list) -> dict:
        """Return mean points, Z-test result and department ratios.

        ``employees`` is the full list; ``winners`` are the unique winners.
        """
        overall_scores = [employee["score"] for employee in employees]
        winner_scores = [winner["score"] for winner in winners]
        overall_mean = statistics.fmean(overall_scores) if overall_scores else None
        winner_mean = statistics.fmean(winner_scores) if winner_scores else None
        z_score, p_value = self.z_test(winner_scores, overall_scores)
        return {
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "departments": self.department_ratios(employees, winners),
        }

    @staticmethod
    def z_test(sample: list, population: list):
        """One-sample Z-test of the sample mean against the population mean.

        Returns (z_score, two_sided_p_value), or (None, None) when the test
        is not applicable.
        """
        n = len(sample)
        if n == 0 or len(population) < 2:
            return None, None
        sigma = statistics.pstdev(population)
        if sigma == 0:
            return None, None
        population_mean = statistics.fmean(population)
        standard_error = sigma / math.sqrt(n)
        z_score = (statistics.fmean(sample) - population_mean) / standard_error
        p_value = math.erfc(abs(z_score) / math.sqrt(2))  # two-sided
        return z_score, p_value

    @staticmethod
    def department_ratios(employees: list, winners: list) -> list:
        """Return per-department population and winner ratios."""
        total_people = len(employees)
        total_winners = len(winners)
        headcount = Counter(department_of(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_of(w["employee_id"]) for w in winners)
        rows = []
        for code in sorted(headcount):
            population_ratio = headcount[code] / total_people if total_people else 0.0
            winner_ratio = (winner_counts.get(code, 0) / total_winners
                            if total_winners else 0.0)
            rows.append({
                "code": code,
                "headcount": headcount[code],
                "population_ratio": population_ratio,
                "winners": winner_counts.get(code, 0),
                "winner_ratio": winner_ratio,
            })
        return rows
