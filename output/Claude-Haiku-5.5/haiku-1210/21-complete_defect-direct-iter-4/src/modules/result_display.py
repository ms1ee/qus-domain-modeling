"""Result presentation, fairness report and TXT export."""
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from utils.console import BLUE, GREEN, RED, colorize
from utils.file_utils import FileUtils
from utils.stats import mean, z_test_mean

PRIZE_COLORS = (RED, BLUE, GREEN)
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results, builds the fairness report and saves TXT files."""

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.results = {}

    def set_results(self, results):
        """results: dict prize name -> list of employee dicts (as returned by execute_lottery)."""
        self.results = {name: list(winners) for name, winners in (results or {}).items()}

    def display_results(self):
        """Print winners grouped by prize with per-prize colors."""
        if not self.results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for index, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            print(colorize(f"--- {prize_name} ({len(winners)} winner(s)) ---", color))
            if not winners:
                print(colorize("  No winners drawn for this prize.", color))
            for number, winner in enumerate(winners, start=1):
                print(colorize(self._format_winner(number, winner), color))
            print()

    @staticmethod
    def _format_winner(number, winner):
        return (
            f"  {number}. {winner['name']} | ID: {winner['employee_id']} | "
            f"Dept: {get_department(winner['employee_id'])} | "
            f"Points: {winner['score']} | "
            f"Length of employment: {winner['tenure']} months"
        )

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _fairness_lines(self, employees):
        lines = []
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z_value, p_value = z_test_mean(winner_scores, population_scores)
        winner_mean = mean(winner_scores)
        population_mean = mean(population_scores)

        lines.append("1. Participation points Z-test (winners vs. all employees)")
        lines.append(f"   Total employees: {len(employees)}")
        lines.append(f"   Total winners: {len(winners)}")
        lines.append(f"   Mean points of winners: {winner_mean:.4f}")
        lines.append(f"   Mean points of all employees: {population_mean:.4f}")
        lines.append(f"   Z statistic: {z_value:.4f}")
        lines.append(f"   p-value (two-sided): {p_value:.4f}")
        if p_value < SIGNIFICANCE_LEVEL:
            lines.append(
                "   Conclusion: significant difference at the 5% level; "
                "winners' points deviate from the overall mean."
            )
        else:
            lines.append(
                "   Conclusion: no significant difference at the 5% level; "
                "consistent with a random draw."
            )

        lines.append("")
        lines.append("2. Department-wise winner ratio vs. department proportion")
        population_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        lines.append(
            f"   {'Dept':<8}{'Headcount':>10}{'Dept %':>10}"
            f"{'Winners':>10}{'Winner %':>10}{'Diff':>10}"
        )
        for dept in sorted(population_counts):
            headcount = population_counts[dept]
            dept_ratio = headcount / total_employees
            win_count = winner_counts.get(dept, 0)
            win_ratio = win_count / total_winners
            diff = win_ratio - dept_ratio
            lines.append(
                f"   {dept:<8}{headcount:>10}{dept_ratio:>10.2%}"
                f"{win_count:>10}{win_ratio:>10.2%}{diff:>+10.2%}"
            )
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n=== Fairness Report ===")
        for line in self._fairness_lines(employees):
            print(line)
        print()

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (draw results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "=== Draw Results ===",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for index, (prize_name, winners) in enumerate(self.results.items(), start=1):
            lines.append(f"{prize_name} ({len(winners)} winner(s)):")
            if not winners:
                lines.append("  No winners drawn for this prize.")
            for number, winner in enumerate(winners, start=1):
                lines.append("  " + self._format_winner(number, winner).strip())
            lines.append("")
        lines.append("=== Fairness Report ===")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its absolute path."""
        path = self.file_utils.make_timestamped_path("lottery_report")
        content = self.generate_report_content(employees)
        return self.file_utils.write_text(path, content)
