import os
import sys
from datetime import datetime

from modules.fairness import FairnessCalculator, SIGNIFICANCE_LEVEL, department_code
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
PRIZE_COLORS = {
    "First Prize": "\033[31m",
    "Second Prize": "\033[34m",
    "Third Prize": "\033[32m",
}


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._fairness = FairnessCalculator()
        if os.name == "nt":
            os.system("")  # Enable ANSI escape handling on Windows terminals

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def get_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def display_results(self):
        print("\n".join(self._result_lines(color=True)))

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        lines = ["Cheng Qingdao District 1 Lottery Results", ""]
        lines += self._result_lines(color=False)
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_file_path(when=datetime.now())
        return self._file_utils.write_text(path, content)

    def _colorize(self, text, prize_name, color):
        code = PRIZE_COLORS.get(prize_name)
        if color and code:
            return f"{code}{text}{ANSI_RESET}"
        return text

    def _result_lines(self, color):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for prize_name, winners in self._results.items():
            header = f"== {prize_name} ({len(winners)} winner(s)) =="
            lines.append(self._colorize(header, prize_name, color))
            if not winners:
                lines.append("  (no winners drawn)")
            for index, employee in enumerate(winners, start=1):
                row = (f"  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                       f"Dept: {department_code(employee['employee_id'])} | "
                       f"Points: {employee['score']} | "
                       f"Tenure: {employee['tenure']} months")
                lines.append(self._colorize(row, prize_name, color))
            lines.append("")
        return lines

    def _verdict(self, p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        winners = self.get_winners()
        lines = [
            "==== Fairness Report ====",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            f"Total winner selections: {len(winners)}",
        ]
        report = self._fairness.compute(employees, winners)
        if report["winner_count"] == 0 or not employees:
            lines.append("No winners available; fairness tests cannot be computed.")
            return lines

        lines += [
            "",
            "[Z-test: participation points of winners vs. overall mean]",
            f"  Mean points of winners: {report['mean_points_of_winners']:.4f}",
            f"  Overall mean points: {report['overall_mean_points']:.4f}",
            f"  Z statistic: {report['z_statistic']:.4f}",
            f"  p-value: {report['z_p_value']:.4f}",
            f"  Result: {self._verdict(report['z_p_value'])}",
            "",
            "[Chi-square test: department winner ratios vs. department proportions]",
            f"  {'Dept':<6}{'Headcount':>10}{'Expected %':>12}{'Winners':>10}{'Winner %':>10}",
        ]
        for row in report["departments"]:
            lines.append(
                f"  {row['code']:<6}{row['headcount']:>10}"
                f"{row['proportion'] * 100:>11.2f}%{row['winners']:>10}"
                f"{row['winner_ratio'] * 100:>9.2f}%")
        lines += [
            f"  Chi-square value (χ²): {report['chi_square']:.4f}",
            f"  Degrees of freedom: {report['chi_square_df']}",
            f"  p-value: {report['chi_square_p_value']:.4f}",
            f"  Result: {self._verdict(report['chi_square_p_value'])}",
            "",
            "Overall conclusion: " + (
                "Statistically consistent with randomness"
                if report["consistent_with_randomness"]
                else "Not statistically consistent with randomness"),
        ]
        return lines
