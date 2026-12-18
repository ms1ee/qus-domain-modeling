"""Fairness analysis of lottery results.

- Points test: one-sample t-test of winners' participation points against the
  overall mean participation points of all employees.
- Department test: chi-square goodness-of-fit of winners per department against
  expected counts derived from department headcount proportions.
"""

from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department_code
from utils.statistics_utils import chi_square_goodness_of_fit, mean, one_sample_t_test


class FairnessAnalyzer:
    SIGNIFICANCE_LEVEL = 0.05
    MIN_EXPECTED_COUNT = 5

    def analyze(self, employees, results):
        """Return a dict describing the fairness evaluation."""
        if not employees:
            raise ValueError("No employees to analyze.")
        winners = [w for winner_list in results.values() for w in winner_list]
        overall_mean = mean([float(e["score"]) for e in employees])

        report = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "winner_count": len(winners),
            "overall_mean_points": overall_mean,
            "winner_mean_points": None,
            "points_t": None,
            "points_p_value": None,
            "dept_chi2": None,
            "dept_p_value": None,
            "dept_df": None,
            "department_rows": [],
            "warnings": [],
            "is_reasonable": False,
        }

        if not winners:
            report["warnings"].append("No winning entries to evaluate.")
            return report

        winner_scores = [float(w["score"]) for w in winners]
        report["winner_mean_points"] = mean(winner_scores)
        if len(winners) >= 2:
            t_value, p_value = one_sample_t_test(winner_scores, overall_mean)
            report["points_t"] = t_value
            report["points_p_value"] = p_value
        else:
            report["warnings"].append("Only one winning entry; the points test was skipped.")

        headcount = Counter(get_department_code(e["employee_id"]) for e in employees)
        win_counts = Counter(get_department_code(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)

        rows, observed, expected = [], [], []
        small_expected = False
        for code in sorted(headcount):
            share = headcount[code] / total_employees
            won = win_counts.get(code, 0)
            exp_count = share * total_winners
            if exp_count < self.MIN_EXPECTED_COUNT:
                small_expected = True
            rows.append({
                "code": code,
                "headcount": headcount[code],
                "share": share,
                "winners": won,
                "win_ratio": won / total_winners,
                "expected": exp_count,
            })
            observed.append(won)
            expected.append(exp_count)

        if len(headcount) >= 2:
            chi2, p_value, df = chi_square_goodness_of_fit(observed, expected)
            report["dept_chi2"] = chi2
            report["dept_p_value"] = p_value
            report["dept_df"] = df
            if small_expected:
                report["warnings"].append(
                    "Some departments have expected counts below 5; "
                    "the chi-square approximation may be inaccurate.")
        else:
            report["warnings"].append("Only one department; the department test was skipped.")

        report["department_rows"] = rows
        checks = [p for p in (report["points_p_value"], report["dept_p_value"]) if p is not None]
        report["is_reasonable"] = bool(checks) and all(p >= self.SIGNIFICANCE_LEVEL for p in checks)
        return report
