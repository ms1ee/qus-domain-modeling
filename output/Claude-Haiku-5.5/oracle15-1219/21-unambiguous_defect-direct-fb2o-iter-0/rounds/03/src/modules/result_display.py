"""Result presentation, fairness analysis and report generation."""

import os
import statistics
from datetime import datetime
from statistics import mean

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.formatting import format_table
from utils.stats_utils import chi_square_test, z_test_mean

SIGNIFICANCE_LEVEL = 0.05
RESULT_FILE_PREFIX = "lottery_result"
RESET = "\033[0m"
PRIZE_COLORS = {
    0: "\033[31m",  # First prize: red
    1: "\033[34m",  # Second prize: blue
    2: "\033[32m",  # Third prize: green
}
RESULT_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure (months)"]


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self, file_utils=None):
        self.results = {}
        self.file_utils = file_utils or FileUtils()
        if os.name == "nt":
            os.system("")  # enable ANSI escape handling on Windows terminals

    def set_results(self, results):
        self.results = dict(results or {})

    # ------------------------------------------------------------------ #
    # Results display
    # ------------------------------------------------------------------ #
    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        print("--- Draw Results ---")
        for index, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(index, "")
            reset = RESET if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if winners:
                table = format_table(RESULT_HEADERS, self._winner_rows(winners))
                for line in table.splitlines():
                    print(f"{color}{line}{reset}")
            else:
                print(f"{color}  No winners.{reset}")
            print()

    @staticmethod
    def _winner_rows(winners):
        return [
            (index, w["name"], w["employee_id"], get_department(w["employee_id"]), w["score"], w["tenure"])
            for index, w in enumerate(winners, start=1)
        ]

    # ------------------------------------------------------------------ #
    # Fairness analysis
    # ------------------------------------------------------------------ #
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                key = str(winner["employee_id"])
                if key not in seen:
                    seen.add(key)
                    unique.append(winner)
        return unique

    def analyze_fairness(self, employees):
        """
        Fairness statistics:
          - Z-test: mean points of unique winners vs overall mean points
            (population standard deviation of all employees' points)
          - Chi-squared goodness-of-fit: department winner counts vs headcount proportions
        """
        employees = list(employees or [])
        winners = self._unique_winners()
        total = len(employees)

        mean_test = None
        if winners and employees:
            scores = [float(e["score"]) for e in employees]
            overall_mean = mean(scores)
            overall_sd = statistics.pstdev(scores)
            mean_test = z_test_mean(
                [float(w["score"]) for w in winners], overall_mean, overall_sd
            )

        dept_rows = []
        dept_test = None
        if employees:
            headcount = {}
            for e in employees:
                dept = get_department(e["employee_id"])
                headcount[dept] = headcount.get(dept, 0) + 1
            winner_counts = {}
            for w in winners:
                dept = get_department(w["employee_id"])
                winner_counts[dept] = winner_counts.get(dept, 0) + 1
            for dept in sorted(headcount):
                share = headcount[dept] / total
                dept_rows.append({
                    "department": dept,
                    "headcount": headcount[dept],
                    "share": share,
                    "expected": len(winners) * share,
                    "observed": winner_counts.get(dept, 0),
                })
            if winners:
                dept_test = chi_square_test(
                    [row["observed"] for row in dept_rows],
                    [row["expected"] for row in dept_rows],
                )

        p_values = [t["p_value"] for t in (mean_test, dept_test) if t is not None]
        if not p_values:
            reasonable = None
            mark = "INCONCLUSIVE"
            verdict = (
                "INCONCLUSIVE - not enough data to run the statistical tests; "
                "the result cannot be marked as reasonable or unreasonable."
            )
        else:
            reasonable = all(p >= SIGNIFICANCE_LEVEL for p in p_values)
            if reasonable:
                mark = "PASSED"
                verdict = (
                    "REASONABLE - randomness check PASSED: the result looks reasonable and "
                    "is consistent with random, fair selection; result marked as reasonable."
                )
            else:
                mark = "FAILED"
                verdict = (
                    "NOT REASONABLE - randomness check FAILED: a significant deviation was "
                    "found (p < 0.05); result marked as not reasonable, review recommended."
                )

        return {
            "winner_count": len(winners),
            "mean_test": mean_test,
            "dept_rows": dept_rows,
            "dept_test": dept_test,
            "reasonable": reasonable,
            "mark": mark,
            "verdict": verdict,
        }

    # ------------------------------------------------------------------ #
    # Report generation
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print(self.generate_report_content(employees))

    def generate_report_content(self, employees):
        employees = list(employees or [])
        analysis = self.analyze_fairness(employees)
        lines = []
        lines.append("=" * 70)
        lines.append("Cheng Qingdao District 1 Lottery - Draw Report")
        lines.append(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
        lines.append(f"Employees in candidate list: {len(employees)}")
        lines.append("=" * 70)
        lines.append("")

        lines.append("[1] DRAW RESULTS")
        if not self.results:
            lines.append("No draw results.")
        for name, winners in self.results.items():
            lines.append("")
            lines.append(f"{name} - {len(winners)} winner(s)")
            if winners:
                lines.append(format_table(RESULT_HEADERS, self._winner_rows(winners)))
            else:
                lines.append("  (no winners: draw was terminated or not performed)")
        lines.append("")

        lines.append("[2] FAIRNESS REPORT")
        lines.append("")
        lines.append("Test 1: Participation points - Z-test (one-sample, normal approximation)")
        lines.append("  H0: mean points of winners equal the overall mean points.")
        mean_test = analysis["mean_test"]
        if mean_test is None:
            lines.append("  Not applicable: no unique winners, or population points have no variance.")
        else:
            lines.append(f"  Unique winners analysed:  {mean_test['n']}")
            lines.append(f"  Mean points of winners:   {mean_test['sample_mean']:.2f}")
            lines.append(f"  Overall mean points:      {mean_test['population_mean']:.2f}")
            lines.append(f"  Population std. dev.:     {mean_test['population_sd']:.2f}")
            lines.append(f"  Z-statistic:              {mean_test['z']:.4f}")
            lines.append(f"  p-value (two-sided):      {mean_test['p_value']:.4f}")
            if mean_test["p_value"] >= SIGNIFICANCE_LEVEL:
                lines.append("  Verdict: no significant difference (p >= 0.05).")
            else:
                lines.append("  Verdict: significant difference from the overall mean (p < 0.05).")
            lines.append("  Note: points-based weighting is expected to favour higher-point employees;")
            lines.append("        a significant difference is not necessarily unfair in that case.")
        lines.append("")

        lines.append("Test 2: Department representation - Chi-squared test (goodness-of-fit)")
        lines.append("  H0: department winner shares equal their headcount proportions.")
        if not analysis["dept_rows"]:
            lines.append("  Not applicable: no employee data.")
        else:
            rows = [
                (
                    r["department"],
                    r["headcount"],
                    f"{r['share'] * 100:.2f}%",
                    f"{r['expected']:.2f}",
                    r["observed"],
                )
                for r in analysis["dept_rows"]
            ]
            lines.append(format_table(
                ["Department", "Headcount", "Proportion", "Expected winners", "Observed winners"],
                rows,
            ))
            dept_test = analysis["dept_test"]
            if dept_test is None:
                lines.append("  Not applicable: no winners drawn or only one department.")
            else:
                lines.append(f"  Chi-squared statistic: {dept_test['chi2']:.4f} (df = {dept_test['df']})")
                lines.append(f"  p-value:               {dept_test['p_value']:.4f}")
                if dept_test["p_value"] >= SIGNIFICANCE_LEVEL:
                    lines.append("  Verdict: department representation is consistent with headcount.")
                else:
                    lines.append("  Verdict: department representation deviates from headcount (p < 0.05).")
                lines.append("  Note: the chi-squared approximation is less reliable when expected")
                lines.append("        counts are below 5.")
        lines.append("")

        lines.append("CONCLUSION")
        lines.append(f"  Significance level: {SIGNIFICANCE_LEVEL}")
        lines.append(f"  Randomness check: {analysis['mark']}")
        lines.append(f"  {analysis['verdict']}")
        lines.append("")
        return "\n".join(lines) + "\n"

    @staticmethod
    def _timestamped_filename(when=None):
        """Name like lottery_result_2024-05-01_12-30-45.txt (Windows-safe timestamp)."""
        when = when or datetime.now()
        return f"{RESULT_FILE_PREFIX}_{when:%Y-%m-%d_%H-%M-%S}.txt"

    def _unique_result_path(self):
        """Timestamped TXT path in the current working directory; adds _N only on collision."""
        base_name = self._timestamped_filename()
        stem, ext = os.path.splitext(base_name)
        directory = os.getcwd()
        candidate = os.path.join(directory, base_name)
        counter = 1
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{stem}_{counter}{ext}")
            counter += 1
        return candidate

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._unique_result_path()
        saved_path = self.file_utils.write_text(path, content)
        return saved_path
