"""Result presentation, fairness evaluation and report export."""

from collections import Counter
from datetime import datetime

from modules import stat_tests
from utils.file_utils import FileUtils

RESET = "\033[0m"
RED = "\033[31m"
BLUE = "\033[34m"
GREEN = "\033[32m"

PRIZE_COLORS = {
    "first prize": RED,
    "second prize": BLUE,
    "third prize": GREEN,
}

SIGNIFICANCE_LEVEL = 0.05
SMALL_SAMPLE_THRESHOLD = 30


class ResultDisplay:
    """Displays draw results, builds fairness reports and saves TXT files."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}

    def set_results(self, results) -> None:
        self._results = {
            name: list(winners) for name, winners in (results or {}).items()
        }

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _department_of(employee_id: str) -> str:
        return employee_id[:2]

    @staticmethod
    def _color_for(prize_name: str) -> str:
        return PRIZE_COLORS.get(prize_name.strip().lower(), "")

    def _all_winners(self) -> list:
        winners = []
        for lst in self._results.values():
            winners.extend(lst)
        return winners

    # ------------------------------------------------------------------ #
    # Draw results
    # ------------------------------------------------------------------ #
    def _results_lines(self, colored: bool = False) -> list:
        lines = ["=== DRAW RESULTS ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self._results.items():
            color = self._color_for(prize_name) if colored else ""
            reset = RESET if color else ""
            lines.append(f"{color}[{prize_name}] ({len(winners)} winner(s)){reset}")
            if not winners:
                lines.append("  (no winners: draw terminated or not enough candidates)")
            else:
                header = (
                    f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}"
                    f"{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
                )
                lines.append(header)
                for index, e in enumerate(winners, start=1):
                    row = (
                        f"  {index:<5}{e['name']:<14}{e['employee_id']:<14}"
                        f"{self._department_of(e['employee_id']):<6}"
                        f"{e['score']:>8}{e['tenure']:>11}"
                    )
                    lines.append(f"{color}{row}{reset}")
            lines.append("")
        return lines

    def display_results(self) -> None:
        print("\n".join(self._results_lines(colored=True)))

    # ------------------------------------------------------------------ #
    # Fairness evaluation
    # ------------------------------------------------------------------ #
    def _evaluate(self, employees) -> dict:
        employees = list(employees)
        winners = self._all_winners()

        overall_scores = [e["score"] for e in employees]
        overall_mean = stat_tests.mean(overall_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = stat_tests.mean(winner_scores)
        points_t, points_p = stat_tests.one_sample_t_test(winner_scores, overall_mean)

        dept_totals = Counter(self._department_of(e["employee_id"]) for e in employees)
        winner_dept_counts = Counter(self._department_of(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        codes = sorted(dept_totals)
        observed = [winner_dept_counts.get(code, 0) for code in codes]
        expected_probs = [dept_totals[code] / total_employees for code in codes] if total_employees else []
        dept_chi2, dept_p, dept_df = stat_tests.chi_square_goodness_of_fit(observed, expected_probs)

        if not winners:
            verdict = "NOT EVALUATED - no winners recorded"
        elif points_p >= SIGNIFICANCE_LEVEL and dept_p >= SIGNIFICANCE_LEVEL:
            verdict = "REASONABLE - no statistically significant deviation detected (alpha = 0.05)"
        else:
            verdict = "REVIEW RECOMMENDED - statistically significant deviation detected (alpha = 0.05)"

        return {
            "generated_at": datetime.now(),
            "winner_count": len(winners),
            "winner_mean_points": winner_mean,
            "overall_mean_points": overall_mean,
            "points_test_statistic": points_t,
            "points_p_value": points_p,
            "department_test_statistic": dept_chi2,
            "department_p_value": dept_p,
            "department_df": dept_df,
            "codes": codes,
            "dept_totals": dept_totals,
            "winner_dept_counts": winner_dept_counts,
            "total_employees": total_employees,
            "verdict": verdict,
        }

    def _fairness_lines(self, employees) -> list:
        report = self._evaluate(employees)
        lines = ["=== FAIRNESS REPORT ==="]
        lines.append(f"Generated at: {report['generated_at'].strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Total winner entries: {report['winner_count']}")
        if report["winner_count"] == 0:
            lines.append(f"Verdict: {report['verdict']}")
            return lines

        lines.append("")
        lines.append("1) Participation points: winners vs. overall (one-sample two-sided t-test)")
        lines.append(f"   Winners' mean points : {report['winner_mean_points']:.4f}")
        lines.append(f"   Overall mean points  : {report['overall_mean_points']:.4f}")
        lines.append(f"   t statistic          : {report['points_test_statistic']:.4f}")
        lines.append(f"   p-value              : {report['points_p_value']:.4f}")
        lines.append("")
        lines.append("2) Department representation (chi-square goodness-of-fit test)")
        lines.append(
            f"   {'Dept':<6}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}"
        )
        total_winners = report["winner_count"]
        for code in report["codes"]:
            headcount = report["dept_totals"][code]
            proportion = headcount / report["total_employees"]
            won = report["winner_dept_counts"].get(code, 0)
            win_ratio = won / total_winners
            lines.append(
                f"   {code:<6}{headcount:>10}{proportion * 100:>11.2f}%"
                f"{won:>9}{win_ratio * 100:>10.2f}%"
            )
        lines.append(f"   chi-square statistic : {report['department_test_statistic']:.4f}")
        lines.append(f"   degrees of freedom   : {report['department_df']}")
        lines.append(f"   p-value              : {report['department_p_value']:.4f}")
        lines.append("")
        if report["winner_count"] < SMALL_SAMPLE_THRESHOLD:
            lines.append(
                "Note: the number of winners is small, so the tests have limited power."
            )
        lines.append(f"Verdict: {report['verdict']}")
        return lines

    def display_fairness_report(self, employees) -> None:
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees) -> str:
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._results_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        return self._file_utils.write_text_file(content, "lottery_report")
