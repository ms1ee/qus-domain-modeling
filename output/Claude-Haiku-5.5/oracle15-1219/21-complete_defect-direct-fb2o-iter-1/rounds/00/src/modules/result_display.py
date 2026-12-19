"""Draw result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime
import os

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats_utils import mean, population_stdev, two_sided_p_value


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    RESET = "\033[0m"
    PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")  # red, blue, green
    ORDINAL_NAMES = ("First Prize", "Second Prize", "Third Prize")

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.results = {}

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------ #
    # Result views
    # ------------------------------------------------------------------ #
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if id(winner) not in seen:
                    seen.add(id(winner))
                    unique.append(winner)
        return unique

    @staticmethod
    def _header_line():
        return "{:<5} {:<12} {:<12} {:<6} {:>8} {:>8}".format(
            "No.", "Name", "Emp ID", "Dept", "Points", "Tenure")

    @staticmethod
    def _row_line(index, employee):
        return "{:<5} {:<12} {:<12} {:<6} {:>8} {:>8}".format(
            index,
            employee["name"],
            employee["employee_id"],
            get_department(employee),
            employee["score"],
            employee["tenure"],
        )

    def _render_results(self, colored):
        if not self.results:
            return "No draw results available."
        lines = []
        for position, (prize_name, winners) in enumerate(self.results.items()):
            if position < len(self.PRIZE_COLORS):
                color = self.PRIZE_COLORS[position] if colored else ""
                reset = self.RESET if colored else ""
            else:
                color = ""
                reset = ""
            title_label = self.ORDINAL_NAMES[position] if position < len(self.ORDINAL_NAMES) else "Other Prize"
            lines.append(f"{color}=== {title_label}: {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append(self._header_line())
                for index, winner in enumerate(winners, start=1):
                    lines.append(f"{color}{self._row_line(index, winner)}{reset}")
            lines.append("")
        return "\n".join(lines)

    def show_results(self, colored=True):
        print()
        print(self._render_results(colored=colored))

    # ------------------------------------------------------------------ #
    # Fairness report
    # ------------------------------------------------------------------ #
    def _fairness_lines(self, employees):
        lines = []
        winners = self._unique_winners()
        all_scores = [float(e["score"]) for e in employees]

        lines.append("--- Participation Points Z-Test ---")
        if not winners or not all_scores:
            lines.append("No winners to evaluate.")
        else:
            population_mean = mean(all_scores)
            sigma = population_stdev(all_scores)
            winner_scores = [float(w["score"]) for w in winners]
            winner_mean = mean(winner_scores)
            n = len(winners)
            if sigma > 0:
                z = (winner_mean - population_mean) / (sigma / math.sqrt(n))
                p_value = two_sided_p_value(z)
                z_text = f"{z:.4f}"
            else:
                equal = winner_mean == population_mean
                z_text = "0.0000" if equal else "inf"
                p_value = 1.0 if equal else 0.0
            lines.append(f"Overall mean points (all employees): {population_mean:.4f}")
            lines.append(f"Mean points of prize winners (n={n}): {winner_mean:.4f}")
            lines.append(f"Z statistic: {z_text}")
            lines.append(f"Two-sided p-value: {p_value:.4f}")
            if p_value < 0.05:
                lines.append("Conclusion: winners' mean points differ significantly from the overall mean (p < 0.05).")
            else:
                lines.append("Conclusion: no significant difference between winners' mean points and the overall mean (p >= 0.05).")
            lines.append("Note: population standard deviation is used; the normal approximation applies.")
        lines.append("")

        lines.append("--- Department Winner Ratios vs. Department Proportions ---")
        if not employees:
            lines.append("No employees available.")
            return lines
        total_employees = len(employees)
        total_winners = len(winners)
        population_counts = Counter(get_department(e) for e in employees)
        winner_counts = Counter(get_department(w) for w in winners)
        lines.append("{:<8} {:>10} {:>14} {:>10} {:>14} {:>12}".format(
            "Dept", "Employees", "Emp. share", "Winners", "Winner share", "Difference"))
        for dept in sorted(population_counts):
            emp_count = population_counts[dept]
            emp_share = emp_count / total_employees
            win_count = winner_counts.get(dept, 0)
            win_share = (win_count / total_winners) if total_winners else 0.0
            diff = win_share - emp_share
            lines.append("{:<8} {:>10} {:>13.2f}% {:>10} {:>13.2f}% {:>+11.2f}pp".format(
                dept, emp_count, emp_share * 100, win_count, win_share * 100, diff * 100))
        lines.append("")
        return lines

    def _fairness_section(self, employees):
        header = ["=== Fairness Report ==="]
        return "\n".join(header + self._fairness_lines(employees))

    def display_fairness_report(self, employees):
        print()
        print(self._fairness_section(employees))
        print()

    # ------------------------------------------------------------------ #
    # File output
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
            self._render_results(colored=False),
            self._fairness_section(employees),
            "",
        ]
        return "\n".join(lines)

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path("lottery_report")
        self.file_utils.write_text(path, content)
        return os.path.abspath(path)
