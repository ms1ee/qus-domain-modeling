"""Fairness analysis: Z-test on winners' points and department ratio comparison."""

import math
import statistics
from collections import Counter

from modules.employee_manager import department_of


class FairnessAnalyzer:
    """Computes fairness statistics for a set of draw results."""

    def analyze(self, employees, results):
        """Return a dictionary of fairness metrics, or None if there are no winners.

        The Z-test compares the mean points of unique winners with the overall mean,
        using the population standard deviation of all employees:
            z = (winner_mean - population_mean) / (population_sd / sqrt(n))
        The two-sided p-value is erfc(|z| / sqrt(2)).
        """
        if not employees:
            return None

        winners = []
        seen = set()
        for prize_winners in results.values():
            for winner in prize_winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        if not winners:
            return None

        total = len(employees)
        all_scores = [float(emp["score"]) for emp in employees]
        win_scores = [float(win["score"]) for win in winners]

        population_mean = statistics.fmean(all_scores)
        population_sd = statistics.pstdev(all_scores)
        winner_mean = statistics.fmean(win_scores)
        n = len(win_scores)

        zero_variance = population_sd == 0
        if zero_variance:
            z_value = 0.0
            p_value = 1.0
        else:
            standard_error = population_sd / math.sqrt(n)
            z_value = (winner_mean - population_mean) / standard_error
            p_value = math.erfc(abs(z_value) / math.sqrt(2))

        headcount = Counter(department_of(emp["employee_id"]) for emp in employees)
        winner_counts = Counter(department_of(win["employee_id"]) for win in winners)

        departments = []
        for dept in sorted(headcount):
            head = headcount[dept]
            won = winner_counts.get(dept, 0)
            departments.append({
                "department": dept,
                "headcount": head,
                "headcount_ratio": head / total,
                "winners": won,
                "winner_ratio": won / n,
                "difference": won / n - head / total,
            })

        return {
            "total_employees": total,
            "winner_count": n,
            "population_mean": population_mean,
            "winner_mean": winner_mean,
            "z": z_value,
            "p_value": p_value,
            "zero_variance": zero_variance,
            "departments": departments,
        }
