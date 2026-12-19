"""Result visualization, fairness report output and TXT export."""

import os
import time
from datetime import datetime

from modules.fairness_report import FairnessAnalyzer, SIGNIFICANCE_LEVEL, department_of
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green
RESULT_FILE_PREFIX = "lottery_result"
RESULT_TIMESTAMP_FORMAT = "%Y-%m-%d_%H-%M-%S"


class ResultDisplay:
    """Displays and exports lottery results and fairness reports."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._analyzer = FairnessAnalyzer()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------ display
    @staticmethod
    def _color_for(index):
        if index < len(PRIZE_COLORS):
            return PRIZE_COLORS[index]
        return ""

    @staticmethod
    def _format_row(position, emp):
        return (
            f"{position:>3} | {emp['name']} | {emp['employee_id']} | "
            f"Dept {department_of(emp)} | Points {emp['score']} | Tenure {emp['tenure']} months"
        )

    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self._color_for(index) if use_color else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            print("  Index | Name | Employee ID | Department | Points | Tenure")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for position, emp in enumerate(winners, start=1):
                print(f"{color}  {self._format_row(position, emp)}{reset}")
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------ content
    def _results_lines(self):
        lines = ["Draw Results", "-" * 60]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append(f"[{prize_name}] winners: {len(winners)}")
            lines.append("  Index | Name | Employee ID | Department | Points | Tenure")
            for position, emp in enumerate(winners, start=1):
                lines.append("  " + self._format_row(position, emp))
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        report = self._analyzer.analyze(self._results, employees)
        lines = [
            "Fairness Report",
            "-" * 60,
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Unique winners evaluated: {report.winner_count}",
        ]
        if report.winner_count == 0:
            lines.append("No winners to evaluate.")
            return lines

        lines.extend([
            f"Participation points - winner mean: {report.winner_mean_points:.2f}, "
            f"overall mean: {report.overall_mean_points:.2f}",
            f"  {report.points_test_name} (points): z = {report.points_test_statistic:.4f}, "
            f"p-value = {report.points_p_value:.4f}",
            f"Department distribution - {report.department_test_name} (department): "
            f"chi2 = {report.department_test_statistic:.4f}, "
            f"df = {report.department_degrees_of_freedom}, "
            f"p-value = {report.department_p_value:.4f}",
            "Department breakdown (code | headcount ratio | winner ratio | winners):",
        ])
        for row in report.department_rows:
            lines.append(
                f"  {row.code} | {row.headcount_ratio * 100:.2f}% | "
                f"{row.winner_ratio * 100:.2f}% | {row.winners}"
            )
        if report.is_reasonable:
            lines.append(
                f"Randomness marking: PASS - Reasonable; "
                f"both p-values >= {SIGNIFICANCE_LEVEL}; no significant deviation detected."
            )
        else:
            lines.append(
                f"Randomness marking: FAIL - Not reasonable; "
                f"a p-value is below {SIGNIFICANCE_LEVEL}; result deviates from expectation."
            )
        return lines

    def generate_report_content(self, employees):
        """Full text of the TXT report (results plus fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            "=" * 60,
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Total employees: {len(employees)}",
            "",
        ]
        lines.extend(self._results_lines())
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """
        Save results and fairness report to a file named
        lottery_result_YYYY-MM-DD_HH-MM-SS.txt and return its path.
        If a file with the same timestamp already exists, wait for the next
        second so the timestamp format is preserved.
        """
        content = self.generate_report_content(employees)
        now = datetime.now()
        filename = self._file_utils.generate_timestamped_filename(
            RESULT_FILE_PREFIX, "txt", now=now
        )
        full_path = os.path.join(self._file_utils.base_dir, filename)
        while os.path.exists(full_path):
            time.sleep(1)
            now = datetime.now()
            filename = self._file_utils.generate_timestamped_filename(
                RESULT_FILE_PREFIX, "txt", now=now
            )
            full_path = os.path.join(self._file_utils.base_dir, filename)
        self._file_utils.write_text(full_path, content)
        return os.path.relpath(full_path)
