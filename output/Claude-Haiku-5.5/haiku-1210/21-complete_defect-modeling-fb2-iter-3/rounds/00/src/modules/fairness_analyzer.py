"""Fairness analysis: Z-test on participation points and department winner ratios."""

import math
import statistics
from collections import Counter

from modules.employee_list import department_code

SIGNIFICANCE_LEVEL = 0.05


def normal_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class FairnessAnalyzer:
    """Compares winners with the overall population."""

    def unique_winners(self, results):
        """Return winners across all prizes, de-duplicated by employee ID, in draw order."""
        seen = set()
        winners = []
        for prize_winners in (results or {}).values():
            for winner in prize_winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        return winners

    def analyze(self, employees, results):
        """Return a dict with the fairness metrics, or None if no winners exist."""
        winners = self.unique_winners(results)
        if not employees or not winners:
            return None

        all_scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores)

        n_all = len(all_scores)
        n_winners = len(winners)
        sample_sd = statistics.stdev(all_scores) if n_all > 1 else 0.0

        if sample_sd == 0:
            z_score = 0.0
            p_value = 1.0 if math.isclose(winner_mean, overall_mean) else 0.0
        else:
            standard_error = sample_sd / math.sqrt(n_winners)
            z_score = (winner_mean - overall_mean) / standard_error
            p_value = 2.0 * (1.0 - normal_cdf(abs(z_score)))

        headcount = Counter(department_code(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_code(w["employee_id"]) for w in winners)
        departments = []
        for code in sorted(headcount):
            winner_count = winner_counts.get(code, 0)
            departments.append({
                "code": code,
                "headcount": headcount[code],
                "department_proportion": headcount[code] / n_all,
                "winner_count": winner_count,
                "winner_ratio": winner_count / n_winners,
            })

        return {
            "winner_count": n_winners,
            "winner_mean_points": winner_mean,
            "overall_mean_points": overall_mean,
            "z_score": z_score,
            "p_value": p_value,
            "departments": departments,
        }
