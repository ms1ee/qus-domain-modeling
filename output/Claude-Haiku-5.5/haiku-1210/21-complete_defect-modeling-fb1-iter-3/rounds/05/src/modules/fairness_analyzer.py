"""Fairness analysis: Z-test on participation points and department winner ratios."""

import math

from modules.employee_list import department_code


class FairnessAnalyzer:
    """Computes fairness statistics for a completed lottery."""

    SIGNIFICANCE_LEVEL = 0.05

    def analyze(self, employees, results) -> dict:
        total = len(employees)
        scores = [float(e["score"]) for e in employees]
        overall_mean = sum(scores) / total if total else 0.0
        # The full employee list is the population, so use the population standard deviation.
        sigma = self._population_std(scores, overall_mean)

        winners = [w for winners_list in results.values() for w in winners_list]
        winner_count = len(winners)
        note = ""

        if winner_count == 0:
            winner_mean = 0.0
            z_score = 0.0
            p_value = 1.0
            note = "No winners to evaluate."
        else:
            winner_mean = sum(float(w["score"]) for w in winners) / winner_count
            if sigma == 0:
                z_score = 0.0
                p_value = 1.0
                note = "Participation points have zero variance; the Z-test is not applicable."
            else:
                z_score = (winner_mean - overall_mean) / (sigma / math.sqrt(winner_count))
                p_value = math.erfc(abs(z_score) / math.sqrt(2))

        dept_totals = {}
        for emp in employees:
            code = department_code(emp["employee_id"])
            dept_totals[code] = dept_totals.get(code, 0) + 1

        dept_wins = {code: 0 for code in dept_totals}
        for winner in winners:
            code = department_code(winner["employee_id"])
            dept_wins[code] = dept_wins.get(code, 0) + 1

        departments = []
        for code in sorted(dept_totals):
            headcount = dept_totals[code]
            wins = dept_wins.get(code, 0)
            departments.append({
                "code": code,
                "headcount": headcount,
                "population_ratio": headcount / total if total else 0.0,
                "winner_count": wins,
                "winner_ratio": wins / winner_count if winner_count else 0.0,
            })

        return {
            "total": total,
            "overall_mean": overall_mean,
            "sigma": sigma,
            "winner_count": winner_count,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "significant": winner_count > 0 and p_value < self.SIGNIFICANCE_LEVEL,
            "note": note,
            "departments": departments,
        }

    @staticmethod
    def _population_std(values: list, mean: float) -> float:
        n = len(values)
        if n == 0:
            return 0.0
        variance = sum((v - mean) ** 2 for v in values) / n
        return math.sqrt(variance)
