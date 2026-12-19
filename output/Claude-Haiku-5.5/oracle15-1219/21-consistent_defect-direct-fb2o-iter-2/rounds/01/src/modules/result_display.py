"""Result presentation, fairness verification and TXT report generation."""

import math
import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import chi_square_pvalue, mean, population_std, two_sided_z_pvalue


class ResultDisplay:
    """Displays draw results, fairness reports and saves them to TXT files."""

    RESET = "\033[0m"
    # First Prize: red, Second Prize: blue, Third Prize: green, others: default
    PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]
    ALPHA = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    @staticmethod
    def _department(employee):
        return str(employee["employee_id"])[:2]

    def _color_for(self, index):
        return self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else ""

    @staticmethod
    def _colorize(text, color, reset):
        if not color:
            return text
        return f"{color}{text}{reset}"

    def _format_winner(self, index, emp):
        return (
            f"{index}. {emp['name']} | ID: {emp['employee_id']} | "
            f"Dept: {self._department(emp)} | Points: {emp['score']} | "
            f"Tenure: {emp['tenure']} months"
        )

    def display_results(self):
        """Print winners grouped by prize with colors for the first three prizes."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        print("\n=== 抽奖结果 ===")
        for position, (name, winners) in enumerate(self._results.items()):
            color = self._color_for(position)
            print(self._colorize(f"--- {name} ({len(winners)} 人) ---", color, self.RESET))
            if not winners:
                print(self._colorize("  （无中奖者）", color, self.RESET))
            for index, emp in enumerate(winners, start=1):
                print(self._colorize("  " + self._format_winner(index, emp), color, self.RESET))

    def _result_lines(self):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results.")
            return lines
        for name, winners in self._results.items():
            lines.append("")
            lines.append(f"--- {name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  (no winners)")
            for index, emp in enumerate(winners, start=1):
                lines.append("  " + self._format_winner(index, emp))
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

    def _conclusion(self, p_value):
        if p_value > self.ALPHA:
            return "Conclusion: Statistically consistent with randomness (p > 0.05)"
        return "Conclusion: Statistically inconsistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        employees = list(employees or [])
        if not employees:
            lines.append("No employee data; fairness report unavailable.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners; fairness report unavailable.")
            return lines

        # Z-test: mean participation points of winners vs overall mean
        all_scores = [float(e["score"]) for e in employees]
        overall_mean = mean(all_scores)
        sigma = population_std(all_scores)
        winner_count = len(winners)
        winner_mean = mean(float(w["score"]) for w in winners)
        if sigma == 0:
            z_stat = 0.0
            p_z = 1.0
        else:
            z_stat = (winner_mean - overall_mean) / (sigma / math.sqrt(winner_count))
            p_z = two_sided_z_pvalue(z_stat)

        lines.append("")
        lines.append("1. Participation points: winners mean vs overall mean (Z-test)")
        lines.append(f"   Overall mean points: {overall_mean:.4f}")
        lines.append(f"   Winners mean points: {winner_mean:.4f}")
        lines.append(f"   Z = {z_stat:.4f}")
        lines.append(f"   p-value = {p_z:.4f}")
        lines.append("   " + self._conclusion(p_z))

        # Chi-square: department winner ratios vs department proportions
        total = len(employees)
        dept_totals = Counter(self._department(e) for e in employees)
        dept_wins = Counter(self._department(w) for w in winners)
        chi2 = 0.0
        lines.append("")
        lines.append("2. Department winner ratio vs headcount proportion (Chi-square test)")
        for dept in sorted(dept_totals):
            share = dept_totals[dept] / total
            expected = winner_count * share
            observed = dept_wins.get(dept, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"   Dept {dept}: headcount share {share * 100:.2f}% | "
                f"winners {observed} ({observed / winner_count * 100:.2f}%)"
            )
        df = len(dept_totals) - 1
        p_chi = chi_square_pvalue(chi2, df)
        lines.append(f"   Chi-square = {chi2:.4f}, df = {df}")
        lines.append(f"   p-value = {p_chi:.4f}")
        lines.append("   " + self._conclusion(p_chi))
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._result_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt and return its absolute path."""
        content = self.generate_report_content(employees)
        filename = self._file_utils.build_result_filename(datetime.now())
        path = os.path.abspath(filename)
        self._file_utils.write_text(path, content)
        return path
