"""Result presentation, fairness report output and TXT export."""

import sys
from datetime import datetime
from typing import Any, Dict, List, Optional

from modules.fairness import (
    CONSISTENT_TEXT,
    NOT_CONSISTENT_TEXT,
    SIGNIFICANCE_LEVEL,
    FairnessAnalyzer,
)
from utils.file_utils import FileUtils

ANSI_RESET = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
}
POSITION_COLORS = {0: "red", 1: "blue", 2: "green"}


class ResultDisplay:
    """Displays draw results and fairness reports and saves them to TXT files."""

    def __init__(self) -> None:
        self._results: Dict[str, List[Dict[str, Any]]] = {}
        self._file_utils = FileUtils()

    def set_results(self, results: Dict[str, List[Dict[str, Any]]]) -> None:
        """Store draw results (prize name -> winners) in prize order."""
        self._results = {str(name): list(winners) for name, winners in (results or {}).items()}

    def has_results(self) -> bool:
        return bool(self._results)

    @staticmethod
    def get_display_color(position: int) -> str:
        """Color name for a prize by its 0-based position: First red, Second blue, Third green, others default."""
        return POSITION_COLORS.get(position, "default")

    @staticmethod
    def _paint(text: str, color_name: str, use_color: bool) -> str:
        if use_color and color_name in ANSI_COLORS:
            return f"{ANSI_COLORS[color_name]}{text}{ANSI_RESET}"
        return text

    @staticmethod
    def _format_winner(index: int, employee: Dict[str, Any]) -> str:
        employee_id = str(employee["employee_id"])
        return (
            f"  {index}. {employee['name']} | ID: {employee_id} | "
            f"Dept: {employee_id[:2]} | Points: {employee['score']} | "
            f"Length of employment: {employee['tenure']} months"
        )

    def display_results(self, use_color: Optional[bool] = None) -> None:
        """Print winners grouped by prize with colors per prize."""
        if not self._results:
            print("No draw results available.")
            return
        if use_color is None:
            use_color = sys.stdout.isatty()

        for position, (prize_name, winners) in enumerate(self._results.items()):
            color_name = self.get_display_color(position)
            title = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            print(self._paint(title, color_name, use_color))
            if not winners:
                print("  (no winners drawn)")
            for index, employee in enumerate(winners, start=1):
                print(self._paint(self._format_winner(index, employee), color_name, use_color))
            print()

    def display_fairness_report(self, employees: List[Dict[str, Any]]) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees: List[Dict[str, Any]]) -> str:
        """Return the plain-text content of the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"{prize_name} ({len(winners)} winner(s)):")
            if not winners:
                lines.append("  (no winners drawn)")
            for index, employee in enumerate(winners, start=1):
                lines.append(self._format_winner(index, employee))
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: List[Dict[str, Any]]) -> str:
        """Save results and the fairness report to a TXT file; return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_result_file(content)

    def _fairness_lines(self, employees: List[Dict[str, Any]]) -> List[str]:
        report = FairnessAnalyzer().analyze(employees, self._results)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
            f"Significance level: {SIGNIFICANCE_LEVEL}",
        ]
        for number, test in enumerate(report.tests, start=1):
            lines.append("")
            lines.append(f"Test {number}: {test.test_type}")
            if test.p_value is None:
                lines.append(f"  Not computed: {test.note}")
                continue
            lines.append(f"  {test.details}")
            lines.append(f"  p-value = {test.p_value:.4f}")
            result_text = CONSISTENT_TEXT if test.is_consistent else NOT_CONSISTENT_TEXT
            lines.append(f"  Result: {result_text}")
        lines.append("")
        lines.append(f"Overall conclusion: {report.conclusion}")
        return lines
