"""Result presentation, fairness report generation and TXT export."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import chi_square_test, mean, z_test_mean


RESET_COLOR = "\033[0m"
PRIZE_COLORS = [
    "\033[31m",  # First Prize: red
    "\033[34m",  # Second Prize: blue
    "\033[32m",  # Third Prize: green
]
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness (possible bias)"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        if os.name == "nt":
            os.system("")  # enable ANSI escape sequences on Windows terminals

    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {
            name: list(winners) for name, winners in (results or {}).items()
        }

    @staticmethod
    def _department(employee_id) -> str:
        return str(employee_id)[:2]

    @staticmethod
    def _colorize(text: str, position: int, use_color: bool) -> str:
        if not use_color or position >= len(PRIZE_COLORS):
            return text
        return f"{PRIZE_COLORS[position]}{text}{RESET_COLOR}"

    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self._results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    def _prize_block_lines(self, use_color: bool) -> list:
        if not self._results:
            return ["No draw results available."]

        lines = []
        for position, (prize_name, winners) in enumerate(self._results.items()):
            header = f"== {prize_name} ({len(winners)} winner(s)) =="
            lines.append(self._colorize(header, position, use_color))
            if not winners:
                lines.append("  (no winners drawn)")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"  {index:>3}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {self._department(employee['employee_id'])} | "
                    f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
                )
                lines.append(self._colorize(row, position, use_color))
            lines.append("")
        return lines

    @staticmethod
    def _conclusion(p_value: float) -> str:
        return CONSISTENT_TEXT if p_value > SIGNIFICANCE_LEVEL else INCONSISTENT_TEXT

    def _fairness_lines(self, employees) -> list:
        employees = list(employees or [])
        winners = self._unique_winners()
        lines = [
            "==== Fairness Report ====",
            f"Total employees: {len(employees)}",
            f"Unique winners: {len(winners)}",
        ]
        if not employees or not winners:
            lines.append("No winners available for fairness analysis.")
            return lines

        population_scores = [e["score"] for e in employees]
        winner_scores = [e["score"] for e in winners]
        z_value, z_p = z_test_mean(winner_scores, population_scores)

        lines += [
            "",
            "[Z-test: participation points of winners vs. overall mean]",
            f"  Winners' mean points: {mean(winner_scores):.4f}",
            f"  Overall mean points:  {mean(population_scores):.4f}",
            f"  Z = {z_value:.4f}, p-value = {z_p:.4f}",
            f"  Conclusion: {self._conclusion(z_p)}",
        ]

        total_by_dept = Counter(self._department(e["employee_id"]) for e in employees)
        win_by_dept = Counter(self._department(e["employee_id"]) for e in winners)
        total_count = len(employees)
        win_count = len(winners)
        departments = sorted(total_by_dept)

        observed = [win_by_dept.get(d, 0) for d in departments]
        expected = [win_count * total_by_dept[d] / total_count for d in departments]
        chi2, chi_p, df = chi_square_test(observed, expected)

        lines += [
            "",
            "[Chi-square test: department winner ratio vs. department proportion]",
            f"  {'Dept':<6}{'Employees':>10}{'Share':>10}{'Winners':>10}{'Expected':>12}",
        ]
        for dept, obs, exp in zip(departments, observed, expected):
            share = total_by_dept[dept] / total_count
            lines.append(
                f"  {dept:<6}{total_by_dept[dept]:>10}{share:>10.2%}{obs:>10}{exp:>12.2f}"
            )
        lines += [
            f"  chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}",
            f"  Conclusion: {self._conclusion(chi_p)}",
        ]
        return lines

    def display_results(self):
        """Print results grouped by prize with prize-specific colors."""
        print("\n".join(self._prize_block_lines(use_color=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees) -> str:
        """Return the full text content of the results TXT file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines += self._prize_block_lines(use_color=False)
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees, directory=None) -> str:
        """Save the results and fairness report as a TXT file. Returns its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path(directory)
        return self._file_utils.write_text(path, content)
