"""Result visualization, fairness report and TXT export."""

import math
import os
import statistics
from collections import Counter
from datetime import datetime

from modules.stats_tests import chi_square_p_value, normal_two_tailed_p_value
from utils.file_utils import FileUtils

SIGNIFICANCE_LEVEL = 0.05
ANSI_RESET = "\033[0m"
# Colors are assigned by prize position: 1st red, 2nd blue, 3rd green, others default.
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors per prize position."""
        print("\n".join(self._result_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        lines = ["", "========== Fairness Report =========="]
        lines.extend(self._fairness_lines(employees))
        print("\n".join(lines))

    def generate_report_content(self, employees):
        """Return the text content of the TXT report."""
        now = datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total employees: {len(employees)}",
            "",
            "========== Draw Results ==========",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("========== Fairness Report ==========")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename()
        path = os.path.join(os.getcwd(), filename)
        return self._file_utils.write_text_file(path, content)

    # ----- helpers -----

    @staticmethod
    def _department(employee):
        return str(employee["employee_id"])[:2]

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                key = winner["employee_id"]
                if key not in seen:
                    seen.add(key)
                    unique.append(winner)
        return unique

    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]

        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if colored and position < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(
                    f"{color}  (no winners: draw terminated or insufficient candidates){reset}"
                )
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. Name: {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._department(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    @staticmethod
    def _conclusion(p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        if not employees:
            return ["No employee data available for fairness analysis."]
        winners = self._unique_winners()
        if not winners:
            return ["No winners available for fairness analysis."]

        lines = []

        # Z-test on participation points: winners' mean vs overall mean.
        all_scores = [float(emp["score"]) for emp in employees]
        population_mean = statistics.mean(all_scores)
        population_sd = statistics.pstdev(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        n = len(winner_scores)
        winner_mean = statistics.mean(winner_scores)

        if population_sd > 0:
            z_value = (winner_mean - population_mean) / (population_sd / math.sqrt(n))
            p_z = normal_two_tailed_p_value(z_value)
        else:
            z_value = 0.0
            p_z = 1.0

        lines.append("1. Participation points (Z-test)")
        lines.append(f"   Overall mean points: {population_mean:.4f}")
        lines.append(f"   Winners mean points: {winner_mean:.4f} (n = {n})")
        lines.append(f"   Z = {z_value:.4f}")
        lines.append(f"   p-value = {p_z:.4f}")
        lines.append(f"   Conclusion: {self._conclusion(p_z)}")
        lines.append("")

        # Chi-square test on department representation.
        headcount = Counter(self._department(emp) for emp in employees)
        won = Counter(self._department(w) for w in winners)
        total_people = len(employees)
        total_winners = len(winners)

        lines.append("2. Department representation (Chi-square test)")
        chi2 = 0.0
        for dept in sorted(headcount):
            proportion = headcount[dept] / total_people
            expected = total_winners * proportion
            observed = won.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"   Dept {dept}: headcount ratio {proportion * 100:.2f}% | "
                f"winner ratio {observed / total_winners * 100:.2f}% | "
                f"expected {expected:.2f} | observed {observed}"
            )

        df = len(headcount) - 1
        if df <= 0:
            lines.append("   Chi-square test not applicable: only one department present.")
        else:
            p_chi = chi_square_p_value(chi2, df)
            lines.append(f"   Chi-square value (chi^2) = {chi2:.4f}, df = {df}")
            lines.append(f"   p-value = {p_chi:.4f}")
            lines.append(f"   Conclusion: {self._conclusion(p_chi)}")
        lines.append("")
        return lines
