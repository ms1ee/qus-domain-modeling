"""Result presentation (colored console output), fairness report and TXT export."""

import os
from datetime import datetime

from modules.employee_list import department_of
from modules.fairness import FairnessAnalyzer, SIGNIFICANCE_LEVEL
from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First: red, Second: blue, Third: green


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self._analyzer = FairnessAnalyzer()

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print the winners grouped by prize with per-prize terminal colors."""
        if not self._results:
            print("No draw results available yet.")
            return
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report (English)."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt; return the path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_result_filename()
        path = self._file_utils.unique_path(os.getcwd(), filename)
        self._file_utils.write_text(path, content)
        return path

    def _result_lines(self, colored):
        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if (colored and index < len(PRIZE_COLORS)) else ""
            reset = RESET_COLOR if color else ""

            lines.append(f"{color}== {prize_name} ({len(winners)} winner(s)) =={reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {position:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        report = self._analyzer.analyze(employees, self._results)
        lines = ["=== Fairness Report ===", f"Unique winners: {report.winner_count}"]
        if report.winner_count == 0:
            lines.append("No winners to analyze.")
            return lines

        lines.append(f"Winner mean participation points: {report.winner_mean_points:.2f}")
        lines.append(f"Overall mean participation points: {report.overall_mean_points:.2f}")
        lines.append(
            f"Z-test (participation points): z = {report.z_statistic:.4f}, "
            f"p-value = {report.z_p_value:.4f} -> {self._mark(report.z_p_value)}"
        )
        lines.append(
            f"Chi-square test (departments): chi2 = {report.chi_square_statistic:.4f}, "
            f"df = {report.degrees_of_freedom}, p-value = {report.chi_square_p_value:.4f} "
            f"-> {self._mark(report.chi_square_p_value)}"
        )
        lines.append("Department comparison:")
        lines.append("  Dept | Population share | Winner share | Observed | Expected")
        for row in report.department_rows:
            lines.append(
                f"  {row['department']:>4} | {row['population_share']:>16.4f} | "
                f"{row['winner_share']:>12.4f} | {row['observed']:>8} | {row['expected']:>8.2f}"
            )
        if report.consistent_with_randomness:
            lines.append("Conclusion: Statistically consistent with randomness")
        else:
            lines.append("Conclusion: Not statistically consistent with randomness")
        return lines

    @staticmethod
    def _mark(p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness"
