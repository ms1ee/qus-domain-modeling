"""Result presentation, fairness report generation and TXT export."""

from datetime import datetime

from modules.employee_manager import get_department
from modules.fairness import analyze, format_report_lines
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
# Colors by prize position: First Prize red, Second Prize blue, Third Prize green, others default.
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def get_results(self):
        return {name: list(winners) for name, winners in self._results.items()}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        print("\n".join(self._format_results(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._format_fairness(employees)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines += self._format_results(colored=False)
        lines.append("")
        lines += self._format_fairness(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt.

        Returns the path of the saved file.
        """
        path = self._file_utils.build_result_path()
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(path, content)

    def _format_results(self, colored):
        lines = ["=== Lottery Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if colored and position < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (no winners)")
                continue
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {get_department(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months{reset}"
                )
        return lines

    def _format_fairness(self, employees):
        analysis = analyze(self._results, employees)
        return format_report_lines(analysis)
