"""Result presentation, fairness analysis and report export."""

import math
import os
from collections import Counter
from datetime import datetime

from modules.employee_manager import department_of
from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, mean, normal_two_sided_p, population_std

RESET_COLOR = "\033[0m"
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")  # First: red, Second: blue, Third: green
ALPHA = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports; exports them as TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        self.output_dir = os.getcwd()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of employees (ordered)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        print(self._format_results(colored=True))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            self._format_results(colored=False),
            "",
        ]
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_result_filename()
        path = os.path.join(self.output_dir, filename)
        self._file_utils.write_text(path, content)
        return path

    # ------------------------------------------------------------ rendering
    def _format_results(self, colored):
        if not self._results:
            return "No draw results available."
        lines = ["==== Draw Results ===="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if colored and position < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  No winners (draw terminated or no candidates).{reset}")
            for idx, emp in enumerate(winners, 1):
                lines.append(
                    f"{color}  {idx}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {department_of(emp['employee_id'])} | "
                    f"Points: {emp['score']} | Tenure: {emp['tenure']} months{reset}"
                )
        return "\n".join(lines)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    @staticmethod
    def _conclusion(p_value):
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        winners = self._unique_winners()
        lines = [
            "==== Fairness Report ====",
            f"Total employees: {len(employees)}",
            f"Unique winners: {len(winners)}",
        ]
        if not employees or not winners:
            lines.append("Fairness tests not applicable: no winners were drawn.")
            return lines

        # Z-test: mean participation points of winners vs overall mean.
        scores = [e["score"] for e in employees]
        overall_mean = mean(scores)
        winners_mean = mean([w["score"] for w in winners])
        sigma = population_std(scores)
        n = len(winners)
        lines.append("")
        lines.append("[Z-test: participation points of winners vs overall mean]")
        lines.append(f"  Overall mean: {overall_mean:.4f}")
        lines.append(f"  Winners mean: {winners_mean:.4f}")
        if sigma == 0:
            z_value = 0.0
            p_value = 1.0
            lines.append("  Note: all participation points are identical; z = 0.")
        else:
            z_value = (winners_mean - overall_mean) / (sigma / math.sqrt(n))
            p_value = normal_two_sided_p(z_value)
        lines.append(f"  z = {z_value:.4f}, p-value = {p_value:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_value)}")

        # Chi-square test: department distribution of winners vs headcount.
        total_n = len(employees)
        total_w = len(winners)
        dept_total = Counter(department_of(e["employee_id"]) for e in employees)
        dept_win = Counter(department_of(w["employee_id"]) for w in winners)
        lines.append("")
        lines.append("[Chi-square test: department distribution of winners vs headcount]")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Share(%)':>10}{'Winners':>9}{'Win share(%)':>14}"
        )
        chi_square = 0.0
        for dept in sorted(dept_total):
            headcount = dept_total[dept]
            wins = dept_win.get(dept, 0)
            expected = total_w * headcount / total_n
            chi_square += (wins - expected) ** 2 / expected
            lines.append(
                f"  {dept:<6}{headcount:>10}{headcount / total_n * 100:>10.2f}"
                f"{wins:>9}{wins / total_w * 100:>14.2f}"
            )
        df = len(dept_total) - 1
        if df <= 0:
            p_chi = 1.0
            lines.append("  Only one department present; chi-square test is not informative.")
        else:
            p_chi = chi_square_sf(chi_square, df)
        lines.append(f"  chi2 = {chi_square:.4f}, df = {df}, p-value = {p_chi:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_chi)}")
        return lines
