"""Result presentation, fairness verification and TXT report generation."""

import datetime
from collections import OrderedDict
from typing import Dict, List

from modules.statistics import chi_square_test, z_test_mean
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports; saves them to TXT files."""

    RESET = "\033[0m"
    # Colors by prize position: first red, second blue, third green, others default.
    POSITION_COLORS = {0: "\033[31m", 1: "\033[34m", 2: "\033[32m"}
    ALPHA = 0.05

    def __init__(self) -> None:
        self._results: Dict[str, List[Dict]] = OrderedDict()
        self._file_utils = FileUtils()

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = OrderedDict((name, [dict(e) for e in winners])
                                    for name, winners in results.items())

    # ------------------------------------------------------------ result views
    def display_results(self) -> None:
        """Print winners grouped by prize with colored prize headers."""
        print(self._render_results(use_color=True))

    def _render_results(self, use_color: bool) -> str:
        if not self._results:
            return "No draw results available. Please run a lottery first."
        lines = ["=== Lottery Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = self.POSITION_COLORS.get(position, "") if use_color else ""
            reset = self.RESET if (use_color and color) else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  (No winners drawn for this prize)")
            for index, employee in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {index}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {self._department(employee)} | Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months{reset}"
                )
        return "\n".join(lines)

    # --------------------------------------------------------------- fairness
    def display_fairness_report(self, employees) -> None:
        """Print the fairness report in English."""
        print(self._render_fairness(employees))

    def _render_fairness(self, employees) -> str:
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return "\n".join(lines)

        winners = self._unique_winners()
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total unique winners: {len(winners)}")
        if not winners:
            lines.append("No winners; fairness analysis is not applicable.")
            return "\n".join(lines)

        # Test 1: participation points, Z-test
        population_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(e["score"]) for e in winners]
        z, z_p = z_test_mean(winner_scores, population_scores)
        winner_mean = sum(winner_scores) / len(winner_scores)
        population_mean = sum(population_scores) / len(population_scores)
        lines.append("")
        lines.append("[1] Participation points (Z-test)")
        lines.append(f"  Mean points of winners: {winner_mean:.2f}")
        lines.append(f"  Overall mean points: {population_mean:.2f}")
        lines.append(f"  Z = {z:.4f}, two-sided p-value = {z_p:.4f}")
        lines.append(f"  Result: {self._verdict(z_p)}")

        # Test 2: department distribution, Chi-square test
        dept_total: Dict[str, int] = OrderedDict()
        for e in employees:
            dept = self._department(e)
            dept_total[dept] = dept_total.get(dept, 0) + 1
        dept_total = OrderedDict(sorted(dept_total.items()))
        dept_win: Dict[str, int] = {dept: 0 for dept in dept_total}
        for e in winners:
            dept_win[self._department(e)] += 1

        total_employees = len(employees)
        winner_count = len(winners)
        observed, expected = [], []
        lines.append("")
        lines.append("[2] Department distribution (Chi-square test)")
        for dept, count in dept_total.items():
            exp = winner_count * count / total_employees
            observed.append(dept_win[dept])
            expected.append(exp)
            win_ratio = dept_win[dept] / winner_count * 100.0
            proportion = count / total_employees * 100.0
            lines.append(
                f"  Dept {dept}: winners {dept_win[dept]} ({win_ratio:.2f}%) | "
                f"department proportion {proportion:.2f}% | expected {exp:.2f}"
            )
        chi2, df, chi_p = chi_square_test(observed, expected)
        lines.append(f"  chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}")
        lines.append(f"  Result: {self._verdict(chi_p)}")

        overall_ok = z_p > self.ALPHA and chi_p > self.ALPHA
        lines.append("")
        lines.append(
            "Overall: " + ("Statistically consistent with randomness" if overall_ok
                           else "Not statistically consistent with randomness")
        )
        return "\n".join(lines)

    def _verdict(self, p_value: float) -> str:
        if p_value > self.ALPHA:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness"

    # ----------------------------------------------------------- TXT output
    def generate_report_content(self, employees) -> str:
        """Plain text content of the TXT report (no ANSI color codes)."""
        now = datetime.datetime.now()
        parts = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            self._render_results(use_color=False),
            "",
            self._render_fairness(employees),
            "",
        ]
        return "\n".join(parts)

    def save_report(self, employees) -> str:
        """Save the TXT report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_file(content, directory=".")

    # ------------------------------------------------------------- utilities
    def _unique_winners(self) -> List[Dict]:
        seen = set()
        unique = []
        for winners in self._results.values():
            for employee in winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    unique.append(employee)
        return unique

    @staticmethod
    def _department(employee: Dict) -> str:
        return str(employee["employee_id"])[:2]
