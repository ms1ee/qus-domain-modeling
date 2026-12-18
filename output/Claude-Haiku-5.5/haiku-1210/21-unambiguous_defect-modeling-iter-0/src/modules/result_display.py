"""Display of draw results, fairness report generation and TXT export."""

import os
from datetime import datetime

from modules.fairness_analyzer import FairnessAnalyzer
from utils.file_utils import FileUtils


class ResultDisplay:
    """Presents lottery results and the fairness report."""

    # First Prize: red, Second Prize: blue, Third Prize: green, others: default
    PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]
    RESET = "\033[0m"
    REPORT_PREFIX = "lottery_result"

    def __init__(self):
        self._results = {}
        self._analyzer = FairnessAnalyzer()
        self._file_utils = FileUtils()

    # ----------------------------------------------------------------- state
    def set_results(self, results):
        """results: dict prize name -> list of employee dicts (as from execute_lottery)."""
        self._results = {name: list(members) for name, members in (results or {}).items()}

    def _all_winners(self):
        winners = []
        for members in self._results.values():
            winners.extend(members)
        return winners

    # --------------------------------------------------------------- results
    def show_results(self):
        """Print the draw results grouped by prize with colors."""
        print(self._render_results(use_color=True))

    def _render_results(self, use_color):
        if not self._results:
            return "No draw results available."
        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[position] if position < len(self.PRIZE_COLORS) else ""
            header = f"[{prize_name}] ({len(winners)} winner(s))"
            lines.append(self._colorize(header, color, use_color))
            if not winners:
                lines.append("  (no winners: not enough eligible candidates, draw terminated)")
            for index, winner in enumerate(winners, 1):
                department = winner["employee_id"][:2]
                line = (
                    f"  {index:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department} | Points: {winner['score']} | "
                    f"Tenure: {winner['tenure']} months"
                )
                lines.append(self._colorize(line, color, use_color))
            lines.append("")
        return "\n".join(lines)

    def _colorize(self, text, color, use_color):
        if use_color and color:
            return f"{color}{text}{self.RESET}"
        return text

    # ------------------------------------------------------------- fairness
    def _fairness_lines(self, employees):
        result = self._analyzer.analyze(employees, self._all_winners())
        alpha = self._analyzer.alpha
        lines = [
            "=== Fairness Report ===",
            f"Total number of winning entries: {result.winner_count}",
            f"Overall mean participation points: {result.mean_overall:.2f}",
            f"Mean participation points of winners: {result.mean_winners:.2f}",
            "",
            "Points test (one-sample two-sided t-test, winners vs overall mean):",
            f"  t = {result.t_statistic:.4f}, p-value = {result.mean_p_value:.4f}",
            "",
            "Department test (chi-square goodness-of-fit, winners vs headcount proportions):",
            f"  chi-square = {result.chi_square:.4f}, df = {result.department_df}, "
            f"p-value = {result.department_p_value:.4f}",
            "Department comparison (headcount share vs winner share):",
        ]
        for row in result.departments:
            lines.append(
                f"  Department {row.code}: headcount {row.headcount} ({row.proportion * 100:.2f}%) | "
                f"winners {row.winners} ({row.winner_share * 100:.2f}%)"
            )
        lines.append("")
        if result.is_reasonable:
            lines.append(
                f"Conclusion: REASONABLE - no significant deviation detected (alpha = {alpha})."
            )
        else:
            lines.append(
                f"Conclusion: QUESTIONABLE - significant deviation detected (alpha = {alpha})."
            )
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------ TXT export
    def generate_report_content(self, employees):
        """Full text content of the TXT file (results + fairness report)."""
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Result Report",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "Algorithm: A-Res (weighted random sampling without replacement)",
            "",
            self._render_results(use_color=False),
            "",
        ]
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report TXT file in the output directory; returns its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_text_report(self.REPORT_PREFIX, "txt", content)
