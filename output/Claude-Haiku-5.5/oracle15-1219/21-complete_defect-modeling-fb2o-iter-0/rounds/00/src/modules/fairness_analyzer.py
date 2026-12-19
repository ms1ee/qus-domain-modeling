"""Fairness statistics: Z-test on winners' points and department ratio comparison."""

import math

from modules.employee_manager import get_department_code

SIGNIFICANCE_LEVEL = 0.05


class FairnessAnalyzer:
    def analyze(self, results, employees):
        """
        Compute fairness statistics.

        Returns a dict with keys: total_employees, winner_count, winner_mean,
        overall_mean, std_dev, z_score, p_value, significant, note,
        department_ratios (list of dicts with code, headcount,
        department_proportion, winner_count, winner_ratio).
        """
        winners = [winner for winners_list in results.values() for winner in winners_list]

        total = len(employees)
        scores = [e["score"] for e in employees]
        overall_mean = sum(scores) / total if total else 0.0
        variance = sum((s - overall_mean) ** 2 for s in scores) / total if total else 0.0
        std_dev = math.sqrt(variance)

        n = len(winners)
        winner_mean = sum(w["score"] for w in winners) / n if n else 0.0

        note = ""
        if n == 0:
            z_score, p_value = 0.0, 1.0
            note = "No winners were drawn; the Z-test cannot be performed."
        elif std_dev == 0:
            z_score, p_value = 0.0, 1.0
            note = "All employees have identical points; the Z-test is not meaningful."
        else:
            standard_error = std_dev / math.sqrt(n)
            z_score = (winner_mean - overall_mean) / standard_error
            p_value = math.erfc(abs(z_score) / math.sqrt(2))  # two-sided

        significant = n > 0 and std_dev > 0 and p_value < SIGNIFICANCE_LEVEL

        dept_headcount = {}
        for employee in employees:
            code = get_department_code(employee["employee_id"])
            dept_headcount[code] = dept_headcount.get(code, 0) + 1

        dept_winners = {}
        for winner in winners:
            code = get_department_code(winner["employee_id"])
            dept_winners[code] = dept_winners.get(code, 0) + 1

        department_ratios = []
        for code in sorted(dept_headcount):
            headcount = dept_headcount[code]
            winner_count = dept_winners.get(code, 0)
            department_ratios.append({
                "code": code,
                "headcount": headcount,
                "department_proportion": headcount / total if total else 0.0,
                "winner_count": winner_count,
                "winner_ratio": winner_count / n if n else 0.0,
            })

        return {
            "total_employees": total,
            "winner_count": n,
            "winner_mean": winner_mean,
            "overall_mean": overall_mean,
            "std_dev": std_dev,
            "z_score": z_score,
            "p_value": p_value,
            "significant": significant,
            "note": note,
            "department_ratios": department_ratios,
        }
