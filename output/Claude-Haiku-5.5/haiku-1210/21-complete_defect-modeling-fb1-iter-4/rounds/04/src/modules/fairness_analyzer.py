"""Fairness statistics: Z-test on winners' points and department ratio comparison."""

import math
import statistics
from collections import Counter

from modules.employee_manager import department_of


class FairnessAnalyzer:
    """Computes fairness metrics for a set of draw results."""

    def analyze(self, employees: list[dict], results: dict[str, list[dict]]) -> dict:
        winners = [winner for group in results.values() for winner in group]
        scores = [employee["score"] for employee in employees]

        overall_mean = statistics.fmean(scores) if scores else 0.0
        winner_count = len(winners)
        winner_mean = statistics.fmean(w["score"] for w in winners) if winners else 0.0
        # Sample standard deviation (ddof=1) of all employees' points.
        sample_sd = statistics.stdev(scores) if len(scores) > 1 else 0.0

        z_score = None
        p_value = None
        if winner_count > 0 and sample_sd > 0:
            z_score = (winner_mean - overall_mean) / (sample_sd / math.sqrt(winner_count))
            # Two-tailed p-value for the standard normal distribution.
            p_value = math.erfc(abs(z_score) / math.sqrt(2))

        return {
            "winner_count": winner_count,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "population_sd": sample_sd,
            "z_score": z_score,
            "p_value": p_value,
            "department_ratios": self._department_ratios(employees, winners),
        }

    @staticmethod
    def _department_ratios(employees: list[dict], winners: list[dict]) -> list[dict]:
        total = len(employees)
        headcount = Counter(department_of(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_of(w["employee_id"]) for w in winners)
        winner_total = len(winners)
        rows = []
        for code in sorted(headcount):
            wins = winner_counts.get(code, 0)
            rows.append(
                {
                    "code": code,
                    "headcount": headcount[code],
                    "department_proportion": headcount[code] / total if total else 0.0,
                    "winners": wins,
                    "winner_ratio": wins / winner_total if winner_total else 0.0,
                }
            )
        return rows
