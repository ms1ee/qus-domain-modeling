"""Result presentation, fairness analysis and report generation."""

import math
import os
from datetime import datetime

from utils.file_utils import FileUtils

RESET = "\033[0m"
# Colours by prize position: first prize red, second blue, third green.
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
REPORT_DIRECTORY = "lottery_results"
REPORT_PREFIX = "lottery_report"
SIGNIFICANCE_LEVEL = 0.05


class ResultDisplay:
    """Displays draw results and produces fairness reports.

    results: dict mapping prize name -> list of employee dicts (in prize order).
    """

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()
        if os.name == "nt":
            os.system("")  # enable ANSI escape sequences in Windows terminals

    def set_results(self, results):
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    # ------------------------------------------------------------ results view
    def display_results(self):
        """Print winners grouped by prize with per-prize colours."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        print("=" * 72)
        print("抽奖结果")
        print("=" * 72)
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            reset = RESET if color else ""
            print(f"{color}【{prize_name}】（共 {len(winners)} 人）{reset}")
            if not winners:
                print(f"{color}  未产生中奖者（本奖项抽奖已终止）{reset}")
            for index, emp in enumerate(winners, start=1):
                print(
                    f"{color}  {index:>3}. {emp['name']} | 工号 {emp['employee_id']} | "
                    f"部门 {emp['employee_id'][:2]} | 积分 {emp['score']} | "
                    f"在职 {emp['tenure']} 个月{reset}"
                )
            print()

    # ------------------------------------------------------------ fairness
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full report text (draw results + fairness report)."""
        lines = [
            "Cheng Qingdao District 1 Lottery - Draw Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._draw_result_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path(REPORT_DIRECTORY, REPORT_PREFIX, "txt")
        return self._file_utils.write_text(path, content)

    # ------------------------------------------------------------ helpers
    def _draw_result_lines(self):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results.")
            return lines
        for position, (prize_name, winners) in enumerate(self._results.items(), start=1):
            lines.append(f"[{position}] {prize_name} - {len(winners)} winner(s)")
            if not winners:
                lines.append("    No eligible winners (draw terminated).")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"    {index:>3}. {emp['name']} | ID {emp['employee_id']} | "
                    f"Dept {emp['employee_id'][:2]} | Points {emp['score']} | "
                    f"Tenure {emp['tenure']} months"
                )
        return lines

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners recorded; fairness analysis is not available.")
            return lines

        scores = [float(emp["score"]) for emp in employees]
        n = len(scores)
        overall_mean = sum(scores) / n
        # The employee list is the full population, so use the population
        # standard deviation (divide by N).
        overall_sd = math.sqrt(sum((x - overall_mean) ** 2 for x in scores) / n)
        winner_scores = [float(emp["score"]) for emp in winners]
        m = len(winner_scores)
        winner_mean = sum(winner_scores) / m

        lines.append("")
        lines.append("1. Participation points: winners vs. overall (Z-test)")
        lines.append(
            f"   Overall: N = {n}, mean = {overall_mean:.4f}, std dev = {overall_sd:.4f}"
        )
        lines.append(f"   Winners: N = {m}, mean = {winner_mean:.4f}")
        if overall_sd == 0:
            lines.append("   Z statistic: N/A (standard deviation of points is zero)")
            lines.append("   p-value: N/A")
        else:
            standard_error = overall_sd / math.sqrt(m)
            z = (winner_mean - overall_mean) / standard_error
            p_value = 2.0 * (1.0 - _normal_cdf(abs(z)))
            lines.append(f"   Z statistic: {z:.4f}")
            lines.append(f"   p-value (two-tailed): {p_value:.4f}")
            if p_value < SIGNIFICANCE_LEVEL:
                conclusion = "significant difference (p < 0.05)"
            else:
                conclusion = "no significant difference (p >= 0.05)"
            lines.append(f"   Conclusion: {conclusion}")

        lines.append("")
        lines.append("2. Department winner ratio vs. department proportion")
        header = (
            f"   {'Dept':<6}{'Headcount':>10}{'Dept %':>10}"
            f"{'Winners':>10}{'Winner %':>11}{'Diff':>10}{'Expected':>10}"
        )
        lines.append(header)
        lines.append("   " + "-" * (len(header) - 3))

        dept_totals = {}
        for emp in employees:
            dept = emp["employee_id"][:2]
            dept_totals[dept] = dept_totals.get(dept, 0) + 1
        dept_winners = {}
        for emp in winners:
            dept = emp["employee_id"][:2]
            dept_winners[dept] = dept_winners.get(dept, 0) + 1

        for dept in sorted(dept_totals):
            total = dept_totals[dept]
            proportion = total / n
            won = dept_winners.get(dept, 0)
            winner_ratio = won / m
            expected = proportion * m
            lines.append(
                f"   {dept:<6}{total:>10}{proportion * 100:>9.2f}%"
                f"{won:>10}{winner_ratio * 100:>10.2f}%"
                f"{(winner_ratio - proportion) * 100:>+9.2f}%{expected:>10.2f}"
            )
        lines.append("")
        lines.append(
            "   Note: 'Expected' is the number of winners a department would receive "
            "if winners were proportional to headcount."
        )
        return lines


def _normal_cdf(x):
    """Cumulative distribution function of the standard normal distribution."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))
