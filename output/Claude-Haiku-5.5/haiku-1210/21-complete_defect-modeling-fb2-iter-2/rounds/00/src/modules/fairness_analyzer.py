"""Fairness statistics: Z-test on winners' points and department ratio comparison."""

import math
import statistics


class FairnessAnalyzer:
    """Computes fairness metrics for a set of draw results."""

    SIGNIFICANCE_LEVEL = 0.05

    def analyze(self, employees, results):
        employees = list(employees or [])
        scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(scores) if scores else 0.0

        winners = self.unique_winners(results)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.fmean(winner_scores) if winner_scores else 0.0

        z_score, p_value = self._z_test(scores, overall_mean, winner_scores)
        departments = self._department_comparison(employees, winners)

        return {
            "total_employees": len(employees),
            "winner_count": len(winners),
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "departments": departments,
            "significant": p_value < self.SIGNIFICANCE_LEVEL and len(winners) > 0,
        }

    @staticmethod
    def unique_winners(results):
        """Winners across all prizes, each employee counted once, in draw order."""
        seen = set()
        winners = []
        for prize_winners in (results or {}).values():
            for employee in prize_winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    @staticmethod
    def _z_test(scores, overall_mean, winner_scores):
        """Two-sided one-sample Z-test of winners' mean points against the overall mean."""
        n = len(winner_scores)
        if n == 0 or len(scores) < 2:
            return 0.0, 1.0
        sigma = statistics.stdev(scores)
        if sigma == 0:
            return 0.0, 1.0
        z = (statistics.fmean(winner_scores) - overall_mean) / (sigma / math.sqrt(n))
        p = math.erfc(abs(z) / math.sqrt(2))
        return z, p

    @staticmethod
    def _department_comparison(employees, winners):
        total = len(employees)
        total_winners = len(winners)
        headcounts = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            headcounts[code] = headcounts.get(code, 0) + 1
        winner_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        rows = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            won = winner_counts.get(code, 0)
            rows.append({
                "code": code,
                "headcount": headcount,
                "proportion": (headcount / total) if total else 0.0,
                "winners": won,
                "winner_ratio": (won / total_winners) if total_winners else 0.0,
            })
        return rows
