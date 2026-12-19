"""Result presentation, fairness report generation and TXT export."""

import math
import os
from collections import Counter
from datetime import datetime
from statistics import mean, pstdev

from utils.file_utils import FileUtils
from utils.stats_utils import chi_square_sf, normal_two_sided_p

SIGNIFICANCE_LEVEL = 0.05
ANSI_RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green


def _department(employee_id):
    """Department code: first 2 digits of the employee ID."""
    return employee_id[:2]


def _label(p_value):
    """Consistency label based on the p-value."""
    if p_value > SIGNIFICANCE_LEVEL:
        return "Statistically consistent with randomness"
    return "Not statistically consistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: dict of prize name -> list of employee dicts."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        """Return True if draw results are available."""
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        print("\n===== 抽奖结果 =====")
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            print(f"{color}--- {prize_name}（{len(winners)} 人）---{reset}")
            if not winners:
                print(f"{color}  （无中奖者）{reset}")
            for position, emp in enumerate(winners, start=1):
                print(
                    f"{color}  {position}. {emp['name']} | 工号 {emp['employee_id']} | "
                    f"部门 {_department(emp['employee_id'])} | 积分 {emp['score']} | "
                    f"工龄 {emp['tenure']} 个月{reset}"
                )
            print()

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content for the TXT result file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as a TXT file; return its path."""
        now = datetime.now()
        content = self.generate_report_content(employees)
        path = self._file_utils.build_result_path(when=now)
        return self._file_utils.write_text(path, content)

    def _results_lines(self):
        """Plain-text lines for draw results."""
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self._results.items():
            lines.append(f"[{prize_name}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for position, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {_department(emp['employee_id'])} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
        return lines

    def _fairness_lines(self, employees):
        """English lines of the fairness report."""
        analysis = self._analyze(employees)
        lines = [
            "=== Fairness Report ===",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        if analysis["winner_count"] == 0:
            lines.append("No winners to analyze.")
            return lines

        lines.extend([
            "1. Z-test: participation points of winners vs. overall mean",
            f"   Overall mean points: {analysis['overall_mean']:.4f}",
            f"   Winners mean points: {analysis['winner_mean']:.4f} (n = {analysis['winner_count']})",
            f"   z = {analysis['z']:.4f}, p-value = {analysis['z_p']:.4f}",
            f"   Result: {_label(analysis['z_p'])}",
            "",
            "2. Chi-square test: department winner ratios vs. department proportions",
            "   Department  Headcount  Proportion  Expected  Observed",
        ])
        for dept, headcount, ratio, expected, observed in analysis["rows"]:
            lines.append(
                f"   {dept:<11} {headcount:>9}  {ratio * 100:>9.2f}%  {expected:>8.2f}  {observed:>8}"
            )
        lines.extend([
            f"   chi2 = {analysis['chi2']:.4f}, df = {analysis['df']}, p-value = {analysis['chi_p']:.4f}",
            f"   Result: {_label(analysis['chi_p'])}",
            "",
            f"Overall conclusion: {analysis['conclusion']}",
        ])
        return lines

    def _unique_winners(self):
        """Unique winners across all prizes (by employee ID)."""
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _analyze(self, employees):
        """Compute Z-test and chi-square test statistics."""
        total = len(employees)
        winners = self._unique_winners()
        winner_count = len(winners)

        all_scores = [float(emp["score"]) for emp in employees]
        overall_mean = mean(all_scores) if all_scores else 0.0
        sigma = pstdev(all_scores) if len(all_scores) > 1 else 0.0

        winner_scores = [float(emp["score"]) for emp in winners]
        winner_mean = mean(winner_scores) if winner_scores else 0.0

        if winner_count == 0 or total < 2 or sigma == 0:
            z_stat = 0.0
            z_p = 1.0
        else:
            z_stat = (winner_mean - overall_mean) / (sigma / math.sqrt(winner_count))
            z_p = normal_two_sided_p(z_stat)

        headcounts = Counter(_department(emp["employee_id"]) for emp in employees)
        observed_counts = Counter(_department(emp["employee_id"]) for emp in winners)
        rows = []
        chi2 = 0.0
        for dept in sorted(headcounts):
            headcount = headcounts[dept]
            ratio = headcount / total if total else 0.0
            expected = winner_count * ratio
            observed = observed_counts.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            rows.append((dept, headcount, ratio, expected, observed))

        df = len(headcounts) - 1
        if winner_count == 0 or df <= 0:
            chi_p = 1.0
        else:
            chi_p = chi_square_sf(chi2, df)

        overall_consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
        conclusion = (
            "Statistically consistent with randomness"
            if overall_consistent
            else "Not statistically consistent with randomness (see p-values above)"
        )
        return {
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "winner_count": winner_count,
            "z": z_stat,
            "z_p": z_p,
            "rows": rows,
            "chi2": chi2,
            "df": df,
            "chi_p": chi_p,
            "conclusion": conclusion,
        }
