"""Presentation of draw results, fairness reports and TXT export."""

import datetime

from modules.employee_manager import department_of
from modules.fairness import FairnessAnalyzer
from utils.console import colorize, prize_color
from utils.file_utils import FileUtils

SIGNIFICANCE_LEVEL = 0.05
_ROW_FORMAT = "{:<6}{:<16}{:<14}{:<12}{:<10}{:<16}"
_TABLE_HEADER = ("No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)")
RESULT_FILE_PREFIX = "lottery_results"


def format_employee_rows(employees):
    """Return table lines (header, separator, rows) for a list of employees."""
    header = _ROW_FORMAT.format(*_TABLE_HEADER)
    lines = [header, "-" * len(header)]
    for index, emp in enumerate(employees, start=1):
        lines.append(_ROW_FORMAT.format(
            index,
            emp["name"],
            emp["employee_id"],
            department_of(emp["employee_id"]),
            emp["score"],
            emp["tenure"],
        ))
    return lines


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}
        self.analyzer = FairnessAnalyzer()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with per-prize terminal colors."""
        if not self.results:
            print("No draw results available.")
            return
        for position, (name, winners) in enumerate(self.results.items()):
            color = prize_color(position)
            print(colorize(f"\n=== {name} ({len(winners)} winner(s)) ===", color))
            if not winners:
                print(colorize("  No winners.", color))
                continue
            for line in format_employee_rows(winners):
                print(colorize(line, color))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content for the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for name, winners in self.results.items():
            lines.append("")
            lines.append(f"[{name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  No winners.")
                continue
            lines.extend(format_employee_rows(winners))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as a TXT file and return its absolute path.

        File name format: lottery_results_YYYYMMDD_HHMMSS.txt
        """
        content = self.generate_report_content(employees)
        filename = self.file_utils.timestamped_filename(RESULT_FILE_PREFIX)
        return self.file_utils.write_text(filename, content)

    @staticmethod
    def _interpret(p_value):
        if p_value >= SIGNIFICANCE_LEVEL:
            return "no significant difference (p >= 0.05)"
        return "significant difference detected (p < 0.05)"

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        report = self.analyzer.analyze(employees, self.results)
        if report is None:
            lines.append("No winners to analyze.")
            return lines

        lines.append(f"Total employees: {report['total_employees']}")
        lines.append(f"Unique winners: {report['winner_count']}")
        lines.append("")
        lines.append("[1] Participation points: winners vs overall mean (Z-test)")
        lines.append(f"  Overall mean points : {report['population_mean']:.2f}")
        lines.append(f"  Winners mean points : {report['winner_mean']:.2f}")
        lines.append(f"  Z statistic         : {report['z']:.4f}")
        lines.append(f"  Two-sided p-value   : {report['p_value']:.4f}")
        if report["zero_variance"]:
            lines.append("  Note: all employees have identical points; the test is not meaningful.")
        else:
            lines.append(f"  Interpretation: {self._interpret(report['p_value'])}.")

        lines.append("")
        lines.append("[2] Department winner ratio vs department proportion")
        lines.append(
            f"  {'Dept':<6}{'Headcount':<11}{'Head%':<10}{'Expected':<10}"
            f"{'Winners':<9}{'Win%':<10}{'Diff%':<10}"
        )
        for dept in report["departments"]:
            lines.append(
                f"  {dept['department']:<6}{dept['headcount']:<11}"
                f"{dept['headcount_ratio'] * 100:<10.2f}{dept['expected']:<10.2f}"
                f"{dept['winners']:<9}{dept['winner_ratio'] * 100:<10.2f}"
                f"{dept['difference'] * 100:<+10.2f}"
            )

        lines.append("")
        lines.append("[3] Randomness check: chi-squared goodness-of-fit test")
        lines.append("  Null hypothesis: winners' departments follow headcount proportions.")
        lines.append(f"  Chi-squared statistic: {report['chi_square']:.4f}")
        lines.append(f"  Degrees of freedom   : {report['chi_df']}")
        lines.append(f"  p-value              : {report['chi_p_value']:.4f}")
        if report["chi_df"] <= 0:
            lines.append("  Note: only one department; the test is not meaningful.")
        else:
            lines.append(f"  Interpretation: {self._interpret(report['chi_p_value'])}.")

        lines.append("")
        lines.append("[4] Overall randomness verdict (alpha = 0.05)")
        z_ok = report["zero_variance"] or report["p_value"] >= SIGNIFICANCE_LEVEL
        chi_ok = report["chi_df"] <= 0 or report["chi_p_value"] >= SIGNIFICANCE_LEVEL
        verdict = "PASS" if (z_ok and chi_ok) else "FAIL"
        lines.append(f"  Z-test (points)        : {'PASS' if z_ok else 'FAIL'}")
        lines.append(f"  Chi-squared (department): {'PASS' if chi_ok else 'FAIL'}")
        if verdict == "PASS":
            lines.append("  Randomness verdict: PASS (draw is statistically consistent with randomness)")
        else:
            lines.append("  Randomness verdict: FAIL (draw deviates significantly from randomness)")
        return lines
