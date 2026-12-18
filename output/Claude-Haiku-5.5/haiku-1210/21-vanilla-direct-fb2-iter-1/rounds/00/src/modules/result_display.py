"""Result presentation, fairness report generation and TXT export."""

import os
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils
from utils.stats import chi_square_test, department_of, mean, z_test_mean

PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First: red, Second: blue, Third: green
COLOR_RESET = "\033[0m"
ALPHA = 0.05


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them as TXT files."""

    def __init__(self, output_dir: str = None):
        self._results = {}
        self._file_utils = FileUtils()
        self._output_dir = output_dir or os.getcwd()

    def set_results(self, results) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(group) for name, group in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    # ------------------------------------------------------------ result view
    def display_results(self) -> None:
        """Print winners grouped by prize with colors for the first three prizes."""
        if not self._results:
            print("暂无抽奖结果。")
            return
        for index, (prize, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = COLOR_RESET if color else ""
            print(f"{color}=== {prize} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {position}. {winner['name']} | {winner['employee_id']} | "
                    f"dept {department_of(winner['employee_id'])} | "
                    f"points {winner['score']} | tenure {winner['tenure']} months{reset}"
                )
            print()

    # ----------------------------------------------------------------- helpers
    def _all_winners(self) -> list:
        return [w for group in self._results.values() for w in group]

    @staticmethod
    def _verdict(p_value: float) -> str:
        if p_value > ALPHA:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"

    def _fairness_lines(self, employees) -> list:
        lines = ["=== Fairness Report ==="]
        if not employees:
            return lines + ["No employee data available."]
        winners = self._all_winners()
        if not winners:
            return lines + ["No winners to evaluate."]

        unique_winners = len({str(w["employee_id"]) for w in winners})
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Winner entries: {len(winners)} (unique winners: {unique_winners})")

        # 1. Z-test on participation points
        population_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(w["score"]) for w in winners]
        z, p_z = z_test_mean(winner_scores, population_scores)
        lines += [
            "",
            "[1] Participation points: Z-test (winners vs. overall mean)",
            f"  Winners' mean points: {mean(winner_scores):.2f}",
            f"  Overall mean points: {mean(population_scores):.2f}",
            f"  Z = {z:.4f}",
            f"  p-value = {p_z:.4f}",
            f"  Result: {self._verdict(p_z)}",
        ]

        # 2. Chi-square test on department distribution
        total = len(employees)
        dept_population = Counter(department_of(e["employee_id"]) for e in employees)
        dept_winners = Counter(department_of(w["employee_id"]) for w in winners)
        expected = {d: len(winners) * c / total for d, c in dept_population.items()}
        chi2, df, p_chi = chi_square_test(dict(dept_winners), expected)
        lines += [
            "",
            "[2] Department distribution: Chi-square test (winners vs. department proportion)",
            f"  {'Dept':<6}{'Winners':>9}{'Win %':>10}{'Pop %':>10}",
        ]
        for dept in sorted(dept_population):
            win_count = dept_winners.get(dept, 0)
            win_ratio = win_count / len(winners) * 100
            pop_ratio = dept_population[dept] / total * 100
            lines.append(f"  {dept:<6}{win_count:>9}{win_ratio:>9.2f}%{pop_ratio:>9.2f}%")
        lines += [
            f"  chi-square (χ²) = {chi2:.4f}",
            f"  degrees of freedom = {df}",
            f"  p-value = {p_chi:.4f}",
            f"  Result: {self._verdict(p_chi)}",
        ]

        overall_ok = p_z > ALPHA and p_chi > ALPHA
        lines += [
            "",
            "Overall conclusion: "
            + (
                "Statistically consistent with randomness"
                if overall_ok
                else "Statistically inconsistent with randomness (review recommended)"
            ),
        ]
        return lines

    # ------------------------------------------------------------- reporting
    def display_fairness_report(self, employees) -> None:
        """Print the fairness report to the terminal (English)."""
        print("\n" + "\n".join(self._fairness_lines(employees)) + "\n")

    def generate_report_content(self, employees) -> str:
        """Full TXT report content: draw results plus fairness report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "=== Draw Results ===",
        ]
        if not self._results:
            lines.append("No draw results.")
        for prize, winners in self._results.items():
            lines.append(f"[{prize}] ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {winner['name']} | {winner['employee_id']} | "
                    f"dept {department_of(winner['employee_id'])} | "
                    f"points {winner['score']} | tenure {winner['tenure']} months"
                )
            lines.append("")
        lines += self._fairness_lines(employees)
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        """Save the TXT report as LotteryResults_YYYYMMDD_HHMMSS.txt. Returns the file path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_output_path(self._output_dir)
        return self._file_utils.write_text(path, content)
