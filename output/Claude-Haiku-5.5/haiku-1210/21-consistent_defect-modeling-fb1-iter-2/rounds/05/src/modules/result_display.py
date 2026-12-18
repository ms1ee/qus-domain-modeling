"""Result presentation, fairness report generation and result file export."""

import datetime
import os
from collections import Counter

from utils import stat_tests
from utils.file_utils import FileUtils

ALPHA = 0.05
RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
CONSISTENT_TEXT = "Statistically consistent with randomness"
NOT_CONSISTENT_TEXT = "Not statistically consistent with randomness (p <= 0.05 in at least one test)"


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of winner dicts (draw order)."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------------ #
    # Results
    # ------------------------------------------------------------------ #
    def display_results(self, use_color=True):
        """Print winners grouped by prize with per-prize colors."""
        if not self._results:
            print("No draw results available.")
            return
        for line in self._result_lines(use_color=use_color):
            print(line)

    def _result_lines(self, use_color):
        lines = ["=== Draw Results ==="]
        for position, (prize, winners) in enumerate(self._results.items()):
            if use_color and position < len(PRIZE_COLORS):
                color, reset = PRIZE_COLORS[position], RESET_COLOR
            else:
                color, reset = "", ""
            lines.append(f"{color}--- {prize} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners drawn){reset}")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"{color}{index:>3}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {emp['employee_id'][:2]} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months{reset}"
                )
            lines.append("")
        return lines

    def _all_winners(self):
        winners = []
        for group in self._results.values():
            winners.extend(group)
        return winners

    # ------------------------------------------------------------------ #
    # Fairness
    # ------------------------------------------------------------------ #
    def _compute_fairness(self, employees):
        winners = self._all_winners()
        if not employees or not winners:
            return None

        all_points = [emp["score"] for emp in employees]
        winner_points = [emp["score"] for emp in winners]
        overall_mean = stat_tests.mean(all_points)
        winners_mean = stat_tests.mean(winner_points)
        z_stat, z_p = stat_tests.z_test_mean(winner_points, all_points)

        total_by_dept = Counter(emp["employee_id"][:2] for emp in employees)
        winners_by_dept = Counter(emp["employee_id"][:2] for emp in winners)
        total_people = len(employees)
        total_winners = len(winners)
        codes = sorted(total_by_dept)
        observed = [winners_by_dept.get(code, 0) for code in codes]
        expected = [total_winners * total_by_dept[code] / total_people for code in codes]
        chi2, df = stat_tests.chi_square_statistic(observed, expected)
        chi_p = stat_tests.chi_square_p_value(chi2, df)

        consistent = z_p > ALPHA and chi_p > ALPHA
        return {
            "overall_mean": overall_mean,
            "winners_mean": winners_mean,
            "z": z_stat,
            "z_p": z_p,
            "chi2": chi2,
            "df": df,
            "chi_p": chi_p,
            "consistent": consistent,
        }

    def _fairness_lines(self, employees):
        stats = self._compute_fairness(employees)
        lines = ["=== Fairness Report ==="]
        if stats is None:
            lines.extend([
                "1. Z-test: mean participation points of winners vs overall mean",
                "   Z = N/A, p-value = N/A (no winners)",
                "2. Chi-square test: department distribution of winners vs headcount proportion",
                "   Chi-square (χ²) = N/A, df = N/A, p-value = N/A (no winners)",
                "Conclusion: No winners available for fairness analysis.",
            ])
            return lines
        lines.extend([
            "1. Z-test: mean participation points of winners vs overall mean",
            f"   Overall mean points: {stats['overall_mean']:.4f}",
            f"   Winners mean points: {stats['winners_mean']:.4f}",
            f"   Z = {stats['z']:.4f}, p-value = {stats['z_p']:.4f}",
            "2. Chi-square test: department distribution of winners vs headcount proportion",
            f"   Chi-square (χ²) = {stats['chi2']:.4f}, df = {stats['df']}, "
            f"p-value = {stats['chi_p']:.4f}",
        ])
        lines.append(f"Conclusion: {CONSISTENT_TEXT if stats['consistent'] else NOT_CONSISTENT_TEXT}")
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report (Z-test and chi-square test)."""
        for line in self._fairness_lines(employees):
            print(line)

    # ------------------------------------------------------------------ #
    # Export
    # ------------------------------------------------------------------ #
    def generate_report_content(self, employees):
        """Return the full text content of the result TXT file."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        if self._results:
            lines.extend(self._result_lines(use_color=False))
        else:
            lines.append("No draw results available.")
            lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save results and fairness report to LotteryResults_YYYYMMDD_HHMMSS.txt.

        Returns the path of the saved file.
        """
        content = self.generate_report_content(employees)
        file_name = FileUtils.build_result_filename(datetime.datetime.now())
        path = os.path.abspath(file_name)
        return self._file_utils.write_text(path, content)
