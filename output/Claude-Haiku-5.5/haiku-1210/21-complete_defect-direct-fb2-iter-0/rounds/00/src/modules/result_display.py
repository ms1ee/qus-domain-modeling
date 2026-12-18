"""Result presentation, fairness verification (Z-test) and TXT report generation."""

import math
import os
import sys
from collections import Counter
from datetime import datetime

from modules.employee_manager import format_employee_table, get_department
from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
PRIZE_COLORS = {
    0: "\033[31m",  # First Prize: red
    1: "\033[34m",  # Second Prize: blue
    2: "\033[32m",  # Third Prize: green
}
SEPARATOR = "=" * 70


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self, file_utils: FileUtils = None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.results = {}

    # -------------------------------------------------------------- results
    def set_results(self, results: dict) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        if not results:
            self.results = {}
            return
        self.results = {name: list(winners) for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self.results)

    def display_results(self) -> None:
        """Print winners grouped by prize, colored by prize rank."""
        if not self.results:
            print("No draw results available yet.")
            return
        use_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ
        print(SEPARATOR)
        print("Draw Results")
        print(SEPARATOR)
        for position, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS.get(position) if use_color else None
            lines = [f"[{name}] - {len(winners)} winner(s)"]
            if winners:
                lines.extend(format_employee_table(winners))
            else:
                lines.append("  No winners (draw terminated or no candidates).")
            for line in lines:
                if color:
                    print(f"{color}{line}{RESET_COLOR}")
                else:
                    print(line)
            print()

    # ------------------------------------------------------------- fairness
    def _all_winners(self) -> list:
        return [winner for winners in self.results.values() for winner in winners]

    def compute_fairness(self, employees: list) -> dict:
        """Compute the Z-test on participation points and department ratios."""
        n = len(employees)
        scores = [float(e["score"]) for e in employees]
        population_mean = sum(scores) / n if n else 0.0
        if n > 1:
            variance = sum((s - population_mean) ** 2 for s in scores) / (n - 1)
            population_std = math.sqrt(variance)
        else:
            population_std = 0.0

        winners = self._all_winners()
        m = len(winners)
        winner_mean = None
        z_value = None
        p_value = None
        reason = None
        if m > 0:
            winner_mean = sum(float(w["score"]) for w in winners) / m
            if population_std > 0:
                z_value = (winner_mean - population_mean) / (population_std / math.sqrt(m))
                p_value = 2.0 * (1.0 - _normal_cdf(abs(z_value)))
            else:
                reason = "population points have zero variance; Z-test not computable"
        else:
            reason = "no winners recorded"

        population_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        department_rows = []
        for dept in sorted(population_counts):
            headcount = population_counts[dept]
            headcount_ratio = headcount / n if n else 0.0
            win_count = winner_counts.get(dept, 0)
            winner_ratio = win_count / m if m else 0.0
            department_rows.append({
                "department": dept,
                "headcount": headcount,
                "headcount_ratio": headcount_ratio,
                "winners": win_count,
                "winner_ratio": winner_ratio,
                "difference": winner_ratio - headcount_ratio,
            })

        return {
            "population_size": n,
            "population_mean": population_mean,
            "population_std": population_std,
            "winner_count": m,
            "winner_mean": winner_mean,
            "z_value": z_value,
            "p_value": p_value,
            "reason": reason,
            "departments": department_rows,
        }

    def _fairness_lines(self, employees: list) -> list:
        lines = [SEPARATOR, "Fairness Report", SEPARATOR]
        if not employees:
            lines.append("No employee data available.")
            return lines
        if not self._all_winners():
            lines.append("No winners recorded; fairness analysis is unavailable.")
            return lines

        stats = self.compute_fairness(employees)
        lines.append("1. Participation points: winners vs. overall (Z-test)")
        lines.append(f"   Overall participants      : {stats['population_size']}")
        lines.append(f"   Overall mean points       : {stats['population_mean']:.4f}")
        lines.append(f"   Overall std deviation     : {stats['population_std']:.4f}")
        lines.append(f"   Winner entries (sample)   : {stats['winner_count']}")
        lines.append(f"   Winners' mean points      : {stats['winner_mean']:.4f}")
        if stats["z_value"] is not None:
            lines.append(f"   Z-statistic               : {stats['z_value']:.4f}")
            lines.append(f"   Two-sided p-value         : {stats['p_value']:.4f}")
            if stats["p_value"] < 0.05:
                verdict = "significant difference at the 5% level (possible bias)"
            else:
                verdict = "no significant difference at the 5% level"
            lines.append(f"   Interpretation            : {verdict}")
        else:
            lines.append(f"   Z-test not computed       : {stats['reason']}")
        lines.append("")
        lines.append("2. Department winner ratios vs. department proportions")
        lines.append(
            f"   {'Dept':<6}{'Headcount':>10}{'Headcount%':>12}"
            f"{'Winners':>10}{'Winner%':>10}{'Diff(pp)':>10}"
        )
        for row in stats["departments"]:
            lines.append(
                f"   {row['department']:<6}{row['headcount']:>10}"
                f"{row['headcount_ratio'] * 100:>11.2f}%"
                f"{row['winners']:>10}"
                f"{row['winner_ratio'] * 100:>9.2f}%"
                f"{row['difference'] * 100:>+10.2f}"
            )
        lines.append(SEPARATOR)
        return lines

    def display_fairness_report(self, employees: list) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # --------------------------------------------------------------- TXT output
    def generate_report_content(self, employees: list) -> str:
        """Build the plain-text content of the TXT report (results + fairness)."""
        lines = [
            SEPARATOR,
            "Cheng Qingdao District 1 Lottery Report",
            SEPARATOR,
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total participants: {len(employees)}",
            "",
            "Draw Results",
            SEPARATOR,
        ]
        if not self.results:
            lines.append("No draw results available.")
        for name, winners in self.results.items():
            lines.append(f"[{name}] - {len(winners)} winner(s)")
            if winners:
                lines.extend(format_employee_table(winners))
            else:
                lines.append("  No winners (draw terminated or no candidates).")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list) -> str:
        """Save the report as a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self.file_utils.build_output_path("lottery_report")
        return self.file_utils.write_text(path, content)
