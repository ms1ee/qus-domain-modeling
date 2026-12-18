"""Result presentation, fairness verification and report generation."""

import math
import statistics
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.console import colorize, format_table, print_table
from utils.file_utils import FileUtils


PRIZE_COLORS = ["red", "blue", "green"]  # First, Second, Third; others default


class ResultDisplay:
    """Displays draw results, fairness analysis, and saves TXT reports."""

    SIGNIFICANCE_LEVEL = 0.05
    TABLE_HEADERS = ["No.", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    def set_results(self, results):
        self.results = {
            name: [dict(w) for w in winners]
            for name, winners in (results or {}).items()
        }

    def has_results(self):
        return bool(self.results)

    def _all_winners(self):
        return [w for winners in self.results.values() for w in winners]

    def _winner_rows(self, winners):
        return [
            [i, w["name"], w["employee_id"], get_department(w["employee_id"]),
             w["score"], w["tenure"]]
            for i, w in enumerate(winners, start=1)
        ]

    # ------------------------------------------------------------------ #
    # Draw results view
    # ------------------------------------------------------------------ #
    def display_results(self):
        if not self.results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for idx, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[idx] if idx < len(PRIZE_COLORS) else None
            print(colorize(f"\n== {prize_name} ({len(winners)} winner(s)) ==", color))
            if not winners:
                print(colorize("  No winners (draw terminated or no eligible candidates).", color))
                continue
            print_table(self.TABLE_HEADERS, self._winner_rows(winners), color=color)

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def _fairness_lines(self, employees):
        lines = ["=" * 64, "FAIRNESS REPORT", "=" * 64]
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines

        total = len(employees)
        population_scores = [float(e["score"]) for e in employees]
        population_mean = statistics.fmean(population_scores)
        population_sd = statistics.pstdev(population_scores)
        winners = self._all_winners()

        lines.append(
            f"Overall participation points: mean = {population_mean:.4f}, "
            f"std = {population_sd:.4f}, n = {total}"
        )
        lines.append("")
        lines.append("1. Participation points Z-test (prize winners vs. overall)")
        if not winners:
            lines.append("   No winners recorded; Z-test not applicable.")
        elif population_sd == 0:
            lines.append("   All employees have identical points; Z-test not applicable.")
        else:
            winner_scores = [float(w["score"]) for w in winners]
            n = len(winner_scores)
            winner_mean = statistics.fmean(winner_scores)
            z = (winner_mean - population_mean) / (population_sd / math.sqrt(n))
            p_value = math.erfc(abs(z) / math.sqrt(2))  # two-tailed normal p-value
            lines.append(f"   Winner records: n = {n}, mean points = {winner_mean:.4f}")
            lines.append(f"   Z statistic = {z:.4f}")
            lines.append(f"   p-value (two-tailed) = {p_value:.4f}")
            if p_value < self.SIGNIFICANCE_LEVEL:
                lines.append(
                    "   Conclusion: winners' mean points differ significantly from the "
                    f"overall mean (p < {self.SIGNIFICANCE_LEVEL})."
                )
            else:
                lines.append(
                    "   Conclusion: no statistically significant difference detected "
                    f"(p >= {self.SIGNIFICANCE_LEVEL})."
                )

        lines.append("")
        lines.append("2. Department representation (winner share vs. headcount share)")
        if not winners:
            lines.append("   Not applicable.")
        else:
            population_counts = Counter(get_department(e["employee_id"]) for e in employees)
            winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
            rows = []
            for dept in sorted(set(population_counts) | set(winner_counts)):
                pop_count = population_counts.get(dept, 0)
                win_count = winner_counts.get(dept, 0)
                pop_ratio = pop_count / total * 100
                win_ratio = win_count / len(winners) * 100
                rows.append([
                    dept,
                    pop_count,
                    f"{pop_ratio:.2f}%",
                    win_count,
                    f"{win_ratio:.2f}%",
                    f"{win_ratio - pop_ratio:+.2f} pp",
                ])
            table_lines = format_table(
                ["Dept", "Headcount", "Headcount %", "Winners", "Winner %", "Difference"],
                rows,
            )
            lines.extend("   " + line for line in table_lines)
        lines.append("=" * 64)
        return lines

    # ------------------------------------------------------------------ #
    # Report generation and saving
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=" * 64,
            "DRAW RESULTS",
            "=" * 64,
        ]
        if not self.results:
            lines.append("No draw results available.")
        else:
            for idx, (prize_name, winners) in enumerate(self.results.items(), start=1):
                lines.append("")
                lines.append(f"[{idx}] {prize_name} - {len(winners)} winner(s)")
                if not winners:
                    lines.append("   No winners (draw terminated or no eligible candidates).")
                    continue
                table_lines = format_table(self.TABLE_HEADERS, self._winner_rows(winners))
                lines.extend("   " + line for line in table_lines)
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.make_output_path("lottery_report")
        return self.file_utils.write_text(path, content)
