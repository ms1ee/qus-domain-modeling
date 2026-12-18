"""Result presentation, fairness report generation and TXT export."""

import datetime
import os

from utils.file_utils import FileUtils
from utils.stats import compute_fairness, department_code


RESET_COLOR = "\033[0m"
RANK_COLORS = {
    1: "\033[31m",  # First Prize: red
    2: "\033[34m",  # Second Prize: blue
    3: "\033[32m",  # Third Prize: green
}
TABLE_HEADER = "No.   Name            Employee ID     Department  Points    Tenure(m)  "


class ResultDisplay:
    """Displays draw results and the fairness report; exports them to TXT."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt in the current directory."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path(os.getcwd())
        self._file_utils.write_text(path, content)
        return path

    # ------------------------------------------------------------------ helpers
    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]

        lines = []
        for rank, (prize_name, winners) in enumerate(self._results.items(), start=1):
            color = RANK_COLORS.get(rank, "") if colored else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append("  No winners were drawn for this prize.")
                lines.append("")
                continue
            lines.append(f"{color}{TABLE_HEADER}{reset}")
            for index, employee in enumerate(winners, start=1):
                row = (
                    f"{index:<6}{employee['name']:<16}{employee['employee_id']:<16}"
                    f"{department_code(employee['employee_id']):<12}"
                    f"{employee['score']:<10}{employee['tenure']:<10}"
                )
                lines.append(f"{color}{row}{reset}")
            lines.append("")
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    def _fairness_lines(self, employees):
        winners = self._unique_winners()
        fair = compute_fairness(employees, winners)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Unique winners: {fair['winner_count']} / Total employees: {len(employees)}",
        ]
        if fair["winner_count"] == 0:
            lines.append("No winners; fairness tests are not applicable.")
            lines.append("Conclusion: Not applicable")
            return lines

        lines.extend([
            "Test 1: Mean participation points of winners vs overall mean (Z-test)",
            f"  Winner mean: {fair['winner_mean']:.2f}; overall mean: {fair['population_mean']:.2f}",
            f"  Z statistic: {fair['z']:.4f}; p-value: {fair['z_p']:.4f}",
            "Test 2: Department-wise winner ratio vs department proportion (Chi-square test)",
            f"  Chi-square: {fair['chi2']:.4f}; degrees of freedom: {fair['df']}; p-value: {fair['chi_p']:.4f}",
            "  Department details (code: headcount, proportion, winners, expected):",
        ])
        for detail in fair["details"]:
            lines.append(
                f"    {detail['code']}: headcount={detail['headcount']}, "
                f"proportion={detail['proportion']:.2%}, winners={detail['observed']}, "
                f"expected={detail['expected']:.2f}"
            )
        if fair["consistent"]:
            conclusion = "Statistically consistent with randomness"
        else:
            conclusion = "Not statistically consistent with randomness (p <= 0.05 in at least one test)"
        lines.append(f"Conclusion: {conclusion}")
        return lines
