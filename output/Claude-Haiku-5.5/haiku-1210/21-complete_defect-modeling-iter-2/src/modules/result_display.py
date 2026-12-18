"""Result presentation, fairness statistics and TXT report generation."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {
            prize_name: [dict(winner) for winner in winners]
            for prize_name, winners in results.items()
        }

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        print(self._format_results(use_color=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report text (draw results plus fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "[Draw Results]",
            self._format_results(use_color=False),
            "",
        ]
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the TXT report and return its file path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path("lottery_report", "txt")
        self._file_utils.write_text(path, content)
        return path

    # ----- formatting helpers -------------------------------------------------

    def _format_results(self, use_color):
        if not self._results:
            return "No draw results available."

        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if use_color and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  (no winners){reset}")
            for index, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. Name: {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months{reset}"
                )
            lines.append("")
        return "\n".join(lines).rstrip()

    def _fairness_lines(self, employees):
        stats = self._compute_statistics(employees)
        lines = [
            "[Fairness Report]",
            f"Total employees: {stats['total']}",
            f"Unique winners: {stats['winner_count']}",
            f"Overall mean points: {stats['overall_mean']:.4f}",
            f"Winners mean points: {stats['winner_mean']:.4f}",
            f"Z-score: {stats['z']:.4f}",
            f"P-value (two-sided): {stats['p']:.4f}",
        ]
        if stats["p"] < SIGNIFICANCE_LEVEL:
            lines.append(
                f"Conclusion: winners' mean points differ significantly from the overall mean (p < {SIGNIFICANCE_LEVEL})."
            )
        else:
            lines.append(
                f"Conclusion: no significant difference in winners' mean points (p >= {SIGNIFICANCE_LEVEL})."
            )
        lines.append("")
        lines.append("Department comparison:")
        lines.append(
            f"{'Dept':<6}{'Headcount':>10}{'Headcount %':>14}{'Winners':>10}{'Winner %':>12}{'Difference':>12}"
        )
        for code, headcount, headcount_ratio, winner_count, winner_ratio in stats["departments"]:
            difference = winner_ratio - headcount_ratio
            lines.append(
                f"{code:<6}{headcount:>10}{headcount_ratio * 100:>13.2f}%"
                f"{winner_count:>10}{winner_ratio * 100:>11.2f}%{difference * 100:>+11.2f}%"
            )
        if not stats["departments"]:
            lines.append("  (no data)")
        return lines

    # ----- statistics ---------------------------------------------------------

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    @staticmethod
    def _department(employee_id):
        return str(employee_id)[:2]

    def _compute_statistics(self, employees):
        total = len(employees)
        scores = [float(e["score"]) for e in employees]
        overall_mean = sum(scores) / total if total else 0.0

        winners = self._unique_winners()
        winner_count = len(winners)
        winner_mean = (
            sum(float(w["score"]) for w in winners) / winner_count if winner_count else 0.0
        )

        if total > 1:
            variance = sum((s - overall_mean) ** 2 for s in scores) / (total - 1)
            std_dev = math.sqrt(variance)
        else:
            std_dev = 0.0

        if winner_count == 0 or total < 2 or std_dev == 0:
            z_score = 0.0
            p_value = 1.0
        else:
            standard_error = std_dev / math.sqrt(winner_count)
            z_score = (winner_mean - overall_mean) / standard_error
            p_value = math.erfc(abs(z_score) / math.sqrt(2))

        headcounts = Counter(self._department(e["employee_id"]) for e in employees)
        winner_counts = Counter(self._department(w["employee_id"]) for w in winners)
        departments = []
        for code in sorted(set(headcounts) | set(winner_counts)):
            headcount = headcounts.get(code, 0)
            headcount_ratio = headcount / total if total else 0.0
            wins = winner_counts.get(code, 0)
            winner_ratio = wins / winner_count if winner_count else 0.0
            departments.append((code, headcount, headcount_ratio, wins, winner_ratio))

        return {
            "total": total,
            "winner_count": winner_count,
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z": z_score,
            "p": p_value,
            "departments": departments,
        }
