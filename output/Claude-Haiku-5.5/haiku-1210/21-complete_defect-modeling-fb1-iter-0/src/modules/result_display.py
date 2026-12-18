"""Result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime
from statistics import mean, pstdev

from modules.employee_list import department_code
from utils.file_utils import FileUtils


RESET_CODE = "\033[0m"
ANSI_COLORS = {
    "red": "\033[31m",
    "blue": "\033[34m",
    "green": "\033[32m",
    "default": "",
}
# Colors by prize rank: First Prize, Second Prize, Third Prize; other prizes use default color.
POSITION_COLORS = ("red", "blue", "green")


def colorize(text, color_name):
    """Wrap text in ANSI color codes for the given color name."""
    code = ANSI_COLORS.get(color_name, "")
    if not code:
        return text
    return f"{code}{text}{RESET_CODE}"


class ResultDisplay:
    """Displays draw results, computes fairness statistics and saves TXT reports."""

    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: {prize name: [employee, ...]} in draw order."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def winner_color(self, position):
        """Return the display color name for a prize at the given 0-based position."""
        if position < len(POSITION_COLORS):
            return POSITION_COLORS[position]
        return "default"

    def display_results(self):
        """Print winners grouped by prize with prize-specific terminal colors."""
        print(self._format_results(use_color=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self._format_fairness(employees))

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results and fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            self._format_results(use_color=False),
            "",
            self._format_fairness(employees),
            "",
        ]
        return "\n".join(lines)

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report", extension="txt")
        self._file_utils.write_text(path, content)
        return path

    def _format_results(self, use_color):
        """Format winners grouped by prize."""
        if not self._results:
            return "No draw results available."

        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self.winner_color(position)
            header = f"=== {prize_name} ({len(winners)} winner(s)) ==="
            lines.append(colorize(header, color) if use_color else header)
            if not winners:
                lines.append("  (no winners)")
            for index, emp in enumerate(winners, start=1):
                row = (
                    f"  {index}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {department_code(emp['employee_id'])} | "
                    f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
                )
                lines.append(colorize(row, color) if use_color else row)
            lines.append("")
        return "\n".join(lines).rstrip()

    def _all_winners(self):
        """Flatten winners across all prizes."""
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    def _calculate_z_test(self, employees, winners):
        """Z-test comparing winners' mean participation points to the overall mean.

        The standard deviation is the population standard deviation of all employees' points.
        """
        overall_scores = [emp["score"] for emp in employees]
        overall_mean = mean(overall_scores) if overall_scores else 0.0
        winner_mean = None
        z_score = None
        p_value = None
        sigma = None
        note = ""

        if winners:
            winner_mean = mean(emp["score"] for emp in winners)

        if not winners:
            note = "no winners drawn"
        elif len(overall_scores) < 2:
            note = "not enough employees"
        else:
            sigma = pstdev(overall_scores)
            if sigma == 0:
                note = "zero variance in participation points"
            else:
                standard_error = sigma / math.sqrt(len(winners))
                z_score = (winner_mean - overall_mean) / standard_error
                p_value = math.erfc(abs(z_score) / math.sqrt(2))

        return {
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "sigma": sigma,
            "z_score": z_score,
            "p_value": p_value,
            "note": note,
        }

    def _department_ratios(self, employees, winners):
        """Return rows of (department, winner ratio, department proportion)."""
        total_employees = len(employees)
        total_winners = len(winners)
        headcount = Counter(department_code(emp["employee_id"]) for emp in employees)
        winner_counts = Counter(department_code(emp["employee_id"]) for emp in winners)

        rows = []
        for code in sorted(headcount):
            proportion = headcount[code] / total_employees if total_employees else 0.0
            winner_ratio = winner_counts.get(code, 0) / total_winners if total_winners else 0.0
            rows.append((code, winner_ratio, proportion))
        return rows

    def _format_fairness(self, employees):
        """Format the fairness report section in English."""
        winners = self._all_winners()
        stats = self._calculate_z_test(employees, winners)

        lines = [
            "=== Fairness Report ===",
            f"Total winner entries: {len(winners)}",
            f"Overall mean participation points: {stats['overall_mean']:.4f}",
        ]

        if stats["winner_mean"] is not None:
            lines.append(f"Winners mean participation points: {stats['winner_mean']:.4f}")

        if stats["z_score"] is None:
            lines.append(f"Z-test: not available ({stats['note']})")
        else:
            p_value = stats["p_value"]
            conclusion = (
                f"significant difference (p < {self.SIGNIFICANCE_LEVEL})"
                if p_value < self.SIGNIFICANCE_LEVEL
                else f"no significant difference (p >= {self.SIGNIFICANCE_LEVEL})"
            )
            lines.append(f"Standard deviation (population): {stats['sigma']:.4f}")
            lines.append(f"Z-score: {stats['z_score']:.4f}")
            lines.append(f"P-value (two-sided): {p_value:.4f}")
            lines.append(f"Conclusion: {conclusion}")

        lines.append("")
        lines.append("Department winner ratios vs. department proportions:")
        lines.append(f"  {'Dept':<6}{'Winner %':>12}{'Headcount %':>14}{'Difference':>13}")
        for code, winner_ratio, proportion in self._department_ratios(employees, winners):
            difference = winner_ratio - proportion
            lines.append(
                f"  {code:<6}{winner_ratio * 100:>11.2f}%{proportion * 100:>13.2f}%{difference * 100:>12.2f}%"
            )
        return "\n".join(lines)
