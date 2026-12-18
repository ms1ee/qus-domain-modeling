"""Result presentation, fairness analysis and TXT report generation."""

import datetime
import math
from collections import OrderedDict

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats import mean, population_std, two_sided_z_pvalue, chi_square_sf


class ResultDisplay:
    """Displays draw results and fairness report, and saves them to TXT."""

    ALPHA = 0.05
    RESET = "\033[0m"
    PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
    CONSISTENT_TEXT = "Statistically consistent with randomness"
    INCONSISTENT_TEXT = "Not statistically consistent with randomness"

    def __init__(self):
        self._results = OrderedDict()
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = OrderedDict(
            (name, list(winners)) for name, winners in (results or {}).items()
        )

    def display_results(self, use_color=True):
        for line in self._result_lines(use_color=use_color):
            print(line)

    def display_fairness_report(self, employees):
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery System - Draw Report",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_result_filename()
        return self._file_utils.write_text_file(filename, content)

    # ----- result formatting -----

    def _result_lines(self, use_color=True):
        lines = ["=== Lottery Results ==="]
        if not self._results:
            lines.append("No draw results.")
            return lines
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""
            reset = self.RESET if (use_color and color) else ""
            prefix = color if use_color else ""
            lines.append("")
            lines.append(f"{prefix}[{prize_name}] ({len(winners)} winner(s)){reset}")
            if not winners:
                lines.append("  No winners.")
                continue
            header = f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(m)':<10}"
            lines.append(f"{prefix}{header}{reset}")
            for number, employee in enumerate(winners, start=1):
                lines.append(
                    f"{prefix}  {number:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                    f"{get_department(employee['employee_id']):<6}{employee['score']:<10}"
                    f"{employee['tenure']:<10}{reset}"
                )
        return lines

    def _all_winners(self):
        seen = set()
        winners = []
        for group in self._results.values():
            for employee in group:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    # ----- fairness analysis -----

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners drawn; fairness analysis skipped.")
            return lines

        total_people = len(employees)
        total_winners = len(winners)
        lines.append(f"Total employees: {total_people}, total winners: {total_winners}")

        # Z-test on participation points
        all_scores = [float(e["score"]) for e in employees]
        pop_mean = mean(all_scores)
        pop_std = population_std(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = mean(winner_scores)
        if pop_std > 0:
            z_value = (winner_mean - pop_mean) / (pop_std / math.sqrt(total_winners))
        else:
            z_value = 0.0
        p_z = two_sided_z_pvalue(z_value)

        lines.append("")
        lines.append("[Z-test] Mean participation points of winners vs. overall mean")
        lines.append(f"  Winners mean: {winner_mean:.4f}")
        lines.append(f"  Overall mean: {pop_mean:.4f}")
        lines.append(f"  Z = {z_value:.4f}, p-value = {p_z:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_z)}")

        # Chi-square test on departments
        population_counts = OrderedDict()
        for employee in employees:
            dept = get_department(employee["employee_id"])
            population_counts[dept] = population_counts.get(dept, 0) + 1
        winner_counts = {}
        for winner in winners:
            dept = get_department(winner["employee_id"])
            winner_counts[dept] = winner_counts.get(dept, 0) + 1

        chi_square = 0.0
        lines.append("")
        lines.append("[Chi-square test] Department winner ratios vs. department proportions")
        lines.append(
            f"  {'Dept':<8}{'Headcount%':<13}{'Winner%':<12}{'Observed':<10}{'Expected':<10}"
        )
        for dept, pop_count in population_counts.items():
            expected = total_winners * pop_count / total_people
            observed = winner_counts.get(dept, 0)
            if expected > 0:
                chi_square += (observed - expected) ** 2 / expected
            lines.append(
                f"  {dept:<8}{pop_count / total_people * 100:<13.2f}"
                f"{observed / total_winners * 100:<12.2f}{observed:<10}{expected:<10.4f}"
            )
        df = len(population_counts) - 1
        p_chi = chi_square_sf(chi_square, df) if df > 0 else 1.0
        lines.append(f"  Chi-square = {chi_square:.4f}, df = {df}, p-value = {p_chi:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_chi)}")

        overall_ok = p_z > self.ALPHA and p_chi > self.ALPHA
        lines.append("")
        lines.append(
            f"Overall fairness verdict: {self.CONSISTENT_TEXT if overall_ok else self.INCONSISTENT_TEXT}"
        )
        return lines

    def _conclusion(self, p_value):
        if p_value > self.ALPHA:
            return self.CONSISTENT_TEXT
        return self.INCONSISTENT_TEXT
