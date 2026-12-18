"""Result presentation, fairness report generation and TXT export."""

import os
from collections import Counter
from datetime import datetime

from modules.employee_manager import get_department
from modules.statistics_utils import (
    chi_square_test,
    mean,
    population_std,
    z_test_mean,
)
from utils.file_utils import FileUtils


RESET_CODE = "\033[0m"
PRIZE_COLORS = ["31", "34", "32"]  # First: red, Second: blue, Third: green
SIGNIFICANCE_LEVEL = 0.05


def _verdict(p_value: float) -> str:
    if p_value > SIGNIFICANCE_LEVEL:
        return "Statistically consistent with randomness"
    return "Not statistically consistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and fairness reports."""

    def __init__(self):
        self._results = {}
        self._order = []
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: dict prize name -> list of employees, as returned by execute_lottery."""
        self._results = {name: list(group) for name, group in results.items()}
        self._order = list(results.keys())

    # ----------------------------------------------------------- results view
    def display_results(self):
        """Print winners grouped by prize with colors for the top three prizes."""
        if not self._order:
            print("No draw results available.")
            return
        for text, color in self._result_entries():
            print(self._paint(text, color))

    def _result_entries(self):
        entries = []
        for index, name in enumerate(self._order):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else None
            group = self._results[name]
            entries.append((f"=== {name} ({len(group)} winner(s)) ===", color))
            if not group:
                entries.append(("  No winners (draw terminated: insufficient candidates).", color))
            else:
                entries.append(
                    (
                        f"  {'No.':>3}  {'Name':<16}{'Employee ID':<14}{'Dept':<6}"
                        f"{'Points':>8}{'Tenure(m)':>11}",
                        color,
                    )
                )
                for i, employee in enumerate(group, start=1):
                    entries.append(
                        (
                            f"  {i:>3}  {employee['name']:<16}{employee['employee_id']:<14}"
                            f"{get_department(employee['employee_id']):<6}"
                            f"{employee['score']:>8}{employee['tenure']:>11}",
                            color,
                        )
                    )
            entries.append(("", None))
        return entries

    @staticmethod
    def _paint(text: str, color: str) -> str:
        if not color or not text:
            return text
        return f"\033[{color}m{text}{RESET_CODE}"

    # --------------------------------------------------------- fairness report
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def _fairness_lines(self, employees):
        separator = "=" * 60
        lines = [separator, "FAIRNESS REPORT", separator]

        winners = [w for name in self._order for w in self._results[name]]
        if not employees:
            lines.append("No employee data available.")
            return lines
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        scores = [e["score"] for e in employees]
        overall_mean = mean(scores)
        winner_scores = [w["score"] for w in winners]

        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winners: {len(winners)}")
        lines.append("")

        lines.append("[1] Z-test: mean participation points of winners vs overall mean")
        lines.append(f"    Overall mean: {overall_mean:.4f}")
        lines.append(f"    Winners' mean: {mean(winner_scores):.4f}")
        z_result = z_test_mean(winner_scores, overall_mean, population_std(scores))
        z_p = None
        if z_result is None:
            lines.append("    Z-test not applicable (no variation in participation points).")
        else:
            z_value, z_p = z_result
            lines.append(f"    z = {z_value:.4f}, p-value = {z_p:.4f}")
            lines.append(f"    Result: {_verdict(z_p)}")
        lines.append("")

        lines.append("[2] Chi-square test: department winner ratios vs department proportions")
        headcount = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        departments = sorted(headcount)
        total_employees = len(employees)
        total_winners = len(winners)
        observed = [winner_counts.get(d, 0) for d in departments]
        expected = [total_winners * headcount[d] / total_employees for d in departments]

        lines.append(
            f"    {'Dept':<8}{'Headcount':>10}{'Proportion':>12}{'Winners':>9}{'Win ratio':>11}"
        )
        for dept, obs in zip(departments, observed):
            lines.append(
                f"    {dept:<8}{headcount[dept]:>10}"
                f"{headcount[dept] / total_employees:>12.2%}"
                f"{obs:>9}{obs / total_winners:>11.2%}"
            )

        chi_result = chi_square_test(observed, expected)
        chi_p = None
        if chi_result is None:
            lines.append("    Chi-square test not applicable (fewer than two departments).")
        else:
            chi2, chi_p, df = chi_result
            lines.append(f"    χ² = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
            lines.append(f"    Result: {_verdict(chi_p)}")
        lines.append("")

        p_values = [p for p in (z_p, chi_p) if p is not None]
        if not p_values:
            lines.append("OVERALL: Insufficient data for a statistical conclusion.")
        elif all(p > SIGNIFICANCE_LEVEL for p in p_values):
            lines.append("OVERALL: Statistically consistent with randomness.")
        else:
            lines.append("OVERALL: Not statistically consistent with randomness (p <= 0.05).")
        lines.append(separator)
        return lines

    # ---------------------------------------------------------------- export
    def generate_report_content(self, employees) -> str:
        """Full text content for the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        for text, _ in self._result_entries():
            lines.append(text)
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save results and fairness report as LotteryResults_YYYYMMDD_HHMMSS.txt."""
        content = self.generate_report_content(employees)
        path = self._file_utils.make_timestamp_filename(directory=None)
        self._file_utils.write_text(path, content)
        return os.path.abspath(path)
