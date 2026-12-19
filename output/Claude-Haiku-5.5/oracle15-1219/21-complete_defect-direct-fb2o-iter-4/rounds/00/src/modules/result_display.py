"""Result presentation, fairness report, and report export."""

import math
from collections import Counter
from datetime import datetime

from modules.employee_manager import (
    format_employee_header,
    format_employee_row,
    get_department,
)
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = (
    "\033[31m",  # First prize: red
    "\033[34m",  # Second prize: blue
    "\033[32m",  # Third prize: green
)


class ResultDisplay:
    """Displays draw results and fairness reports, and exports them to TXT."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self.results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize, colored by prize position."""
        if not self.results:
            print("No draw results available.")
            return

        for index, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            else:
                print(f"{color}{format_employee_header()}{reset}")
                for i, emp in enumerate(winners, start=1):
                    print(f"{color}{format_employee_row(i, emp)}{reset}")
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report content (results and fairness report)."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "DRAW RESULTS",
            "-" * 60,
        ]
        if not self.results:
            lines.append("No draw results available.")
        for name, winners in self.results.items():
            lines.append(f"[{name}] {len(winners)} winner(s)")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append("  " + format_employee_header())
                for i, emp in enumerate(winners, start=1):
                    lines.append("  " + format_employee_row(i, emp))
            lines.append("")

        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path("lottery_report", "txt")
        return self.file_utils.write_text(path, content)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees):
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]

        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        # 1. Z-test: mean participation points of winners vs overall mean.
        scores = [float(e["score"]) for e in employees]
        population_mean = sum(scores) / len(scores)
        population_std = math.sqrt(
            sum((s - population_mean) ** 2 for s in scores) / len(scores)
        )

        winner_scores = [float(w["score"]) for w in winners]
        n = len(winner_scores)
        winner_mean = sum(winner_scores) / n

        if population_std == 0:
            z_stat = 0.0
        else:
            z_stat = (winner_mean - population_mean) / (population_std / math.sqrt(n))
        p_value = math.erfc(abs(z_stat) / math.sqrt(2))  # two-sided

        lines.append("1. Participation points: winners vs. overall mean (Z-test)")
        lines.append(
            f"   Overall mean points : {population_mean:.2f} "
            f"(N={len(scores)}, std={population_std:.2f})"
        )
        lines.append(f"   Winners mean points : {winner_mean:.2f} (n={n})")
        lines.append(f"   Z statistic         : {z_stat:.4f}")
        lines.append(f"   Two-sided p-value   : {p_value:.4f}")
        if p_value < 0.05:
            lines.append(
                "   Conclusion          : Significant difference at alpha=0.05; "
                "winners' points deviate from the overall mean."
            )
        else:
            lines.append(
                "   Conclusion          : No significant difference at alpha=0.05; "
                "consistent with random selection."
            )

        # 2. Department winner ratio vs department proportion.
        population_depts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_depts = Counter(get_department(w["employee_id"]) for w in winners)

        lines.append("")
        lines.append("2. Department winner ratio vs. department proportion")
        lines.append(f"   {'Dept':<6} {'Headcount%':>12} {'Winners%':>10} {'Diff(pp)':>10}")
        for dept in sorted(population_depts):
            pop_pct = population_depts[dept] / len(employees) * 100
            win_pct = winner_depts.get(dept, 0) / n * 100
            lines.append(
                f"   {dept:<6} {pop_pct:>11.2f}% {win_pct:>9.2f}% {win_pct - pop_pct:>+10.2f}"
            )
        lines.append("=" * 60)
        return lines
