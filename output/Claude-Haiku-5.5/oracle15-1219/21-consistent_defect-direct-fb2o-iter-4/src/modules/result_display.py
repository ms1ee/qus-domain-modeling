"""Result presentation, fairness report and TXT export."""

import math
import sys
from collections import Counter
from datetime import datetime

from modules.employee_manager import format_employee_table, get_department
from utils.file_utils import FileUtils
from utils.stats_utils import (
    chi_square_p_value,
    mean,
    population_std,
    two_sided_p_from_z,
)


ALPHA = 0.05
COLOR_CODES = {
    0: "\033[91m",  # First Prize: red
    1: "\033[94m",  # Second Prize: blue
    2: "\033[92m",  # Third Prize: green
}
COLOR_RESET = "\033[0m"


def _verdict(p_value):
    if p_value > ALPHA:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self, use_color=None):
        self._results = {}
        self._use_color = sys.stdout.isatty() if use_color is None else bool(use_color)
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = {
            name: list(winners) for name, winners in (results or {}).items()
        }

    def display_results(self):
        print("\n".join(self._result_lines(colored=self._use_color)))

    def display_fairness_report(self, employees):
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        header = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        body = self._result_lines(colored=False) + [""] + self._fairness_lines(employees)
        return "\n".join(header + body) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        filename = FileUtils.make_result_filename()
        return self._file_utils.save_text(content, filename)

    # ---- results -------------------------------------------------------

    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]
        lines = ["=== Draw Results ==="]
        for index, (name, winners) in enumerate(self._results.items()):
            group = self._group_lines(name, winners)
            color = COLOR_CODES.get(index) if colored else None
            if color:
                group = [color + line + COLOR_RESET for line in group]
            lines.append("")
            lines.extend(group)
        return lines

    def _group_lines(self, name, winners):
        lines = [f"--- {name} ({len(winners)} winner(s)) ---"]
        if not winners:
            lines.append("  No winners (draw terminated or no candidates available).")
            return lines
        lines.extend(format_employee_table(winners))
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    # ---- fairness ------------------------------------------------------

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        total = len(employees)
        winner_count = len(winners)
        lines.append(f"Total employees: {total}")
        lines.append(f"Total winners: {winner_count}")
        if winner_count == 0:
            lines.append("No winners to evaluate.")
            return lines

        # Z-test on participation points.
        all_scores = [e["score"] for e in employees]
        overall_mean = mean(all_scores)
        sigma = population_std(all_scores, overall_mean)
        winners_mean = mean(w["score"] for w in winners)
        if sigma == 0:
            z = 0.0
        else:
            z = (winners_mean - overall_mean) / (sigma / math.sqrt(winner_count))
        p_z = two_sided_p_from_z(z)

        lines += [
            "",
            "[1] Participation points (Z-test)",
            f"  Overall mean points: {overall_mean:.4f}",
            f"  Winners mean points: {winners_mean:.4f}",
            f"  Z statistic: {z:.4f}",
            f"  p-value: {p_z:.4f}",
            f"  Conclusion: {_verdict(p_z)}",
        ]

        # Chi-square test on department representation.
        dept_total = Counter(get_department(e["employee_id"]) for e in employees)
        dept_won = Counter(get_department(w["employee_id"]) for w in winners)
        departments = sorted(dept_total)
        df = len(departments) - 1

        lines += [
            "",
            "[2] Department representation (Chi-square test)",
            f"  {'Dept':<8}{'Headcount':>10}{'Share':>10}{'Winners':>10}"
            f"{'Win ratio':>12}{'Expected':>12}",
        ]
        chi2 = 0.0
        for dept in departments:
            headcount = dept_total[dept]
            share = headcount / total
            observed = dept_won.get(dept, 0)
            expected = winner_count * share
            chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"  {dept:<8}{headcount:>10}{share * 100:>9.2f}%{observed:>10}"
                f"{observed / winner_count * 100:>11.2f}%{expected:>12.4f}"
            )

        if df < 1:
            p_chi = 1.0
            lines.append("  Only one department present; chi-square test not applicable.")
        else:
            p_chi = chi_square_p_value(chi2, df)

        lines += [
            f"  chi-square (χ²) value: {chi2:.4f}",
            f"  Degrees of freedom: {df}",
            f"  p-value: {p_chi:.4f}",
            f"  Conclusion: {_verdict(p_chi)}",
        ]

        overall_ok = p_z > ALPHA and p_chi > ALPHA
        lines += [
            "",
            "Overall: " + (
                "Statistically consistent with randomness"
                if overall_ok
                else "Statistically inconsistent with randomness (p <= 0.05)"
            ),
        ]
        return lines
