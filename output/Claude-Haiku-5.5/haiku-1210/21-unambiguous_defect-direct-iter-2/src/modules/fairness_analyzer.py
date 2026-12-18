"""Fairness analysis: participation-points t-test and department chi-square test."""

from collections import Counter

from modules.employee_manager import get_department
from utils.stats_utils import chi_square_p_value, mean, one_sample_t_test


SIGNIFICANCE_LEVEL = 0.05
MIN_EXPECTED_COUNT = 5


class FairnessAnalyzer:
    """Computes fairness statistics for a set of draw results."""

    def __init__(self, alpha=SIGNIFICANCE_LEVEL):
        self.alpha = alpha

    def analyze(self, employees, results):
        """Analyze fairness.

        employees: full employee list.
        results: dict prize name -> list of winner dicts.
        Returns a dictionary with the test statistics and an overall verdict.
        """
        winners = [w for group in results.values() for w in group]
        total = len(employees)

        scores = [float(e["score"]) for e in employees]
        overall_mean = mean(scores) if scores else 0.0
        winner_scores = [float(w["score"]) for w in winners]

        score_test = {
            "winner_count": len(winners),
            "winner_mean": mean(winner_scores) if winners else None,
            "overall_mean": overall_mean,
            "t_statistic": None,
            "p_value": None,
        }
        if len(winners) >= 2 and scores:
            t_stat, p_val = one_sample_t_test(winner_scores, overall_mean)
            score_test["t_statistic"] = t_stat
            score_test["p_value"] = p_val

        dept_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        winner_total = len(winners)

        dept_rows = []
        for dept in sorted(dept_counts):
            headcount = dept_counts[dept]
            share = headcount / total if total else 0.0
            won = winner_counts.get(dept, 0)
            dept_rows.append(
                {
                    "department": dept,
                    "headcount": headcount,
                    "share": share,
                    "winners": won,
                    "winner_share": (won / winner_total) if winner_total else None,
                }
            )

        chi_test = {
            "chi_square": None,
            "df": None,
            "p_value": None,
            "low_expected_cells": 0,
        }
        if winner_total > 0 and len(dept_rows) >= 2:
            chi2 = 0.0
            low_cells = 0
            for row in dept_rows:
                expected = winner_total * row["share"]
                if expected < MIN_EXPECTED_COUNT:
                    low_cells += 1
                if expected > 0:
                    chi2 += (row["winners"] - expected) ** 2 / expected
            df = len(dept_rows) - 1
            chi_test.update(
                {
                    "chi_square": chi2,
                    "df": df,
                    "p_value": chi_square_p_value(chi2, df),
                    "low_expected_cells": low_cells,
                }
            )

        p_values = [p for p in (score_test["p_value"], chi_test["p_value"]) if p is not None]
        if not p_values:
            verdict = "INSUFFICIENT DATA"
        elif all(p >= self.alpha for p in p_values):
            verdict = "REASONABLE"
        else:
            verdict = "REVIEW RECOMMENDED"

        return {
            "alpha": self.alpha,
            "points_test": score_test,
            "department_rows": dept_rows,
            "department_test": chi_test,
            "winner_total": winner_total,
            "verdict": verdict,
        }
