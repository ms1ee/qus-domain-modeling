"""Result presentation: colored winner groups, fairness report output, and TXT export."""

import os
from datetime import datetime

from modules.fairness import compute_fairness
from utils.console import BLUE, GREEN, RED, colorize
from utils.file_utils import FileUtils

# Colors by prize rank in the configured order: 1st red, 2nd blue, 3rd green, others default.
PRIZE_RANK_COLORS = [RED, BLUE, GREEN]


class ResultDisplay:
    """Shows and exports draw results and the fairness report."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self.last_saved_path = None

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery (order preserved)."""
        self._results = {name: list(winners or []) for name, winners in dict(results).items()}

    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_RANK_COLORS[rank] if rank < len(PRIZE_RANK_COLORS) else None
            print(colorize(f"--- {prize_name} ({len(winners)} winner(s)) ---", color))
            if not winners:
                print(colorize("  (no winners: draw terminated or not enough candidates)", color))
            for index, winner in enumerate(winners, start=1):
                print(colorize(self._format_winner(index, winner), color))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        report = compute_fairness(employees, self._results)
        print()
        print("\n".join(self._fairness_lines(report)))

    def generate_report_content(self, employees):
        """Return the plain-text content for the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results available.")
        for prize_name, winners in self._results.items():
            lines.append(f"--- {prize_name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  (no winners: draw terminated or not enough candidates)")
            for index, winner in enumerate(winners, start=1):
                lines.append(self._format_winner(index, winner))
            lines.append("")
        report = compute_fairness(employees, self._results)
        lines.extend(self._fairness_lines(report))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as TXT. Returns the saved file path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path()
        saved_path = self._file_utils.write_text(path, content)
        self.last_saved_path = saved_path
        return saved_path

    @staticmethod
    def _format_winner(index, winner):
        return (
            f"{index:>4}. {winner['name']:<12} ID: {winner['employee_id']:<10} "
            f"Dept: {winner['employee_id'][:2]:<4} Points: {winner['score']:<6} "
            f"Length of employment: {winner['tenure']} months"
        )

    @staticmethod
    def _fairness_lines(report):
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {report.generated_at:%Y-%m-%d %H:%M:%S}",
        ]
        if report.winner_count == 0:
            lines.append(f"Conclusion: {report.conclusion}")
            return lines
        lines.extend(
            [
                "[Participation points: Z-test]",
                f"  Winners' mean points : {report.winners_mean:.4f}",
                f"  Overall mean points  : {report.overall_mean:.4f}",
                f"  Z-score              : {report.z_score:.4f}",
                f"  p-value              : {report.z_test_p_value:.4f}",
                "[Department distribution: Chi-square test]",
                f"  {'Department':<12}{'Headcount':>10}{'Proportion':>12}"
                f"{'Winners':>9}{'Winner ratio':>14}",
            ]
        )
        for row in report.department_rows:
            lines.append(
                f"  {row['department']:<12}{row['headcount']:>10}{row['proportion']:>12.2%}"
                f"{row['winner_count']:>9}{row['winner_ratio']:>14.2%}"
            )
        lines.extend(
            [
                f"  Chi-square value     : {report.chi_square_value:.4f}",
                f"  Degrees of freedom   : {report.chi_square_df}",
                f"  p-value              : {report.chi_square_p_value:.4f}",
                f"Conclusion: {report.conclusion}",
            ]
        )
        return lines
