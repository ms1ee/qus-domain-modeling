"""Fairness statistics: Z-test on winners' points and chi-squared test on departments."""

from collections import Counter
from datetime import datetime

from utils.stat_utils import chi_square_p_value, mean, population_std, z_test_mean


class FairnessAnalyzer:
    """Computes the fairness report for a completed draw."""

    SIGNIFICANCE_LEVEL = 0.05

    def analyze(self, employees, results):
        """Return a dictionary describing the fairness report."""
        if not employees:
            raise ValueError("员工名单为空，无法生成公平性报告")
        results = results or {}
        winners = [winner for group in results.values() for winner in group]
        total_employees = len(employees)

        all_points = [e["score"] for e in employees]
        overall_mean = mean(all_points)
        overall_sigma = population_std(all_points)
        winner_points = [w["score"] for w in winners]
        winner_mean = mean(winner_points) if winners else 0.0
        if winners:
            points_stat, points_p = z_test_mean(winner_points, overall_mean, overall_sigma)
        else:
            points_stat, points_p = 0.0, 1.0

        headcount = Counter(e["employee_id"][:2] for e in employees)
        winner_counts = Counter(w["employee_id"][:2] for w in winners)
        total_winners = len(winners)

        department_stats = []
        chi_square = 0.0
        contributing_departments = 0
        for code in sorted(headcount):
            count = headcount[code]
            proportion = count / total_employees
            winner_count = winner_counts.get(code, 0)
            winner_ratio = winner_count / total_winners if total_winners else 0.0
            department_stats.append({
                "department": code,
                "headcount": count,
                "department_proportion": proportion,
                "winner_count": winner_count,
                "winner_ratio": winner_ratio,
            })
            expected = total_winners * proportion
            if expected > 0:
                chi_square += (winner_count - expected) ** 2 / expected
                contributing_departments += 1

        degrees_of_freedom = contributing_departments - 1
        if total_winners and degrees_of_freedom > 0:
            department_p = chi_square_p_value(chi_square, degrees_of_freedom)
        else:
            chi_square = 0.0
            department_p = 1.0
            degrees_of_freedom = max(degrees_of_freedom, 0)

        alpha = self.SIGNIFICANCE_LEVEL
        is_reasonable = bool(winners) and points_p >= alpha and department_p >= alpha
        mark = "PASS" if is_reasonable else "FAIL"

        return {
            "generated_at": datetime.now(),
            "winner_count": total_winners,
            "winner_mean_points": winner_mean,
            "overall_mean_points": overall_mean,
            "overall_points_sigma": overall_sigma,
            "points_test_statistic": points_stat,
            "points_p_value": points_p,
            "department_test_statistic": chi_square,
            "department_degrees_of_freedom": degrees_of_freedom,
            "department_p_value": department_p,
            "department_statistics": department_stats,
            "is_reasonable": is_reasonable,
            "mark": mark,
        }
