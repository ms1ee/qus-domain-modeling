"""Result presentation, fairness report display and TXT export."""
import datetime

from modules.fairness import CONSISTENT_TEXT, INCONSISTENT_TEXT, evaluate_fairness
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First red, Second blue, Third green


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of employee dicts (in draw order)."""
        self._results = {name: list(group) for name, group in (results or {}).items()}

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        print("\n".join(self._result_lines(use_color=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full plain-text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report to a timestamped TXT file; return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_result_file(content)

    def _result_lines(self, use_color):
        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if (use_color and position < len(PRIZE_COLORS)) else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)}) ==={reset}")
            if not winners:
                lines.append("  (no winners)")
            for index, emp in enumerate(winners, 1):
                lines.append(
                    f"{color}  {index}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            lines.append("")
        if not self._results:
            lines.append("No draw results available.")
        return lines

    def _fairness_lines(self, employees):
        report = evaluate_fairness(employees, self._results)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Winner slots evaluated: {report.winner_count}",
        ]
        for test in report.tests:
            lines.append(
                f"{test.test_name}: statistic={test.statistic:.4f}, "
                f"p-value={test.p_value:.4f}"
            )
            if test.detail:
                lines.append(f"  Detail: {test.detail}")
            verdict = CONSISTENT_TEXT if test.passed else INCONSISTENT_TEXT
            lines.append(f"  Result: {verdict}")
        for note in report.notes:
            lines.append(f"Note: {note}")
        lines.append(f"Conclusion: {report.conclusion}")
        return lines
