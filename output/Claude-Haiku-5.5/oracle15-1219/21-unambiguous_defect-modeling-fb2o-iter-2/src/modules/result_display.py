"""Result presentation: colored winner lists, fairness report and TXT export."""

import os
from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
PRIZE_COLORS = {
    0: "\033[91m",  # First Prize: red
    1: "\033[94m",  # Second Prize: blue
    2: "\033[92m",  # Third Prize: green
}


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    OUTPUT_DIRECTORY = "."
    REPORT_PREFIX = "lottery_results"

    def __init__(self):
        if os.name == "nt":
            os.system("")  # enable ANSI escape sequences on Windows terminals
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()
        self.output_directory = self.OUTPUT_DIRECTORY

    def set_results(self, results):
        """Store draw results (dict prize name -> list of employee dicts)."""
        self._results = {name: list(winners) for name, winners in dict(results).items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print the colored winner list grouped by prize."""
        print(self._render_results(use_color=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        report = self._analyzer.analyze(employees, self._results)
        print(self._render_fairness(report))

    def generate_report_content(self, employees):
        """Plain-text content of the TXT report (results plus fairness report)."""
        report = self._analyzer.analyze(employees, self._results)
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees in list: {len(employees)}",
            "",
            self._render_results(use_color=False),
            "",
            self._render_fairness(report),
            "",
        ]
        return "\n".join(lines)

    def save_report(self, employees):
        """Save the TXT report with a timestamped file name. Returns the file path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(
            self.output_directory, self.REPORT_PREFIX, content)

    def _render_results(self, use_color):
        if not self._results:
            return "No draw results available."
        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS.get(index, "") if use_color else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (No winners: draw terminated due to insufficient "
                             f"candidates){reset}")
            for position, emp in enumerate(winners, start=1):
                code = emp["employee_id"][:2]
                lines.append(
                    f"{color}  {position}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {code} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}")
        return "\n".join(lines)

    def _render_fairness(self, report):
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Number of winner entries: {report.winner_count}",
            f"Winner mean participation points: {report.winner_mean_points:.2f}",
            f"Overall mean participation points: {report.overall_mean_points:.2f}",
        ]
        for test in report.tests:
            lines.append(f"{test.test_name}: statistic = {test.statistic:.4f}, "
                         f"p-value = {test.p_value:.4f}")
        if report.department_rows:
            lines.append("Department comparison:")
            lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Dept %':>10}"
                         f"{'Winners':>10}{'Winner %':>10}")
            for row in report.department_rows:
                lines.append(f"  {row.code:<6}{row.headcount:>10}"
                             f"{row.headcount_ratio:>10.2%}{row.winner_count:>10}"
                             f"{row.winner_ratio:>10.2%}")
        lines.append(f"Conclusion: {report.conclusion}")
        if report.is_reasonable:
            lines.append("Randomness check: PASS")
            lines.append("Result: Reasonable (PASS)")
        else:
            lines.append("Randomness check: FAIL")
            lines.append("Result: Unreasonable (FAIL)")
        return "\n".join(lines)
