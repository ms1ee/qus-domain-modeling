"""Display, fairness reporting and file export of lottery results."""

import datetime

from modules.fairness import FairnessAnalyzer, format_fairness_report, format_marking
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
# Colors by draw order: First Prize red, Second Prize blue, Third Prize green, others default.
PRIZE_COLOR_BY_POSITION = ["red", "blue", "green"]
RESULT_FILE_PREFIX = "lottery_result"


class ResultDisplay:
    """Presents draw results, fairness reports and saves them as TXT files."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------------ #
    # Terminal display
    # ------------------------------------------------------------------ #
    def display_results(self):
        print("=== Draw Results ===")
        if not self._results:
            print("No draw results available.")
            return
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self._color_for_position(position)
            prefix = ANSI_COLORS[color] if color else ""
            suffix = ANSI_RESET if color else ""
            print(f"{prefix}--- {prize_name} ({len(winners)} winner(s)) ---{suffix}")
            if not winners:
                print(f"{prefix}  No winners (draw terminated or no candidates).{suffix}")
            for index, winner in enumerate(winners, start=1):
                print(f"{prefix}{self._format_winner_line(index, winner)}{suffix}")
            print()

    def display_fairness_report(self, employees):
        print(self._fairness_text(employees))

    # ------------------------------------------------------------------ #
    # File content and export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        now = datetime.datetime.now()
        lines = []
        lines.append("Cheng Qingdao District 1 Lottery Report")
        lines.append(f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Total employees in list: {len(employees)}")
        lines.append("")
        lines.append("=== Draw Results ===")
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  No winners (draw terminated or no candidates).")
            for index, winner in enumerate(winners, start=1):
                lines.append(self._format_winner_line(index, winner))
            lines.append("")
        lines.append(self._fairness_text(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped(RESULT_FILE_PREFIX, content)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _color_for_position(position):
        if position < len(PRIZE_COLOR_BY_POSITION):
            return PRIZE_COLOR_BY_POSITION[position]
        return None

    @staticmethod
    def _format_winner_line(index, winner):
        return (
            f"  {index}. {winner['name']} | ID: {winner['employee_id']} | "
            f"Dept: {winner['employee_id'][:2]} | Points: {winner['score']} | "
            f"Length of employment: {winner['tenure']} months"
        )

    def _fairness_text(self, employees):
        if not self._results:
            return (
                "No draw results available. Run a lottery first to generate a fairness report.\n"
                + format_marking(False)
            )
        analyzer = FairnessAnalyzer(employees, self._results)
        return format_fairness_report(analyzer.analyze())
