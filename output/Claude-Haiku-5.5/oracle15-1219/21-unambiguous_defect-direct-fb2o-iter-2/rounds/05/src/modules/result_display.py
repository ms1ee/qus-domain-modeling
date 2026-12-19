"""Result presentation, fairness verification and report export."""

import math
import os
import time
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
RESET_COLOR = "\033[0m"
SIGNIFICANCE_LEVEL = 0.05
REPORT_PREFIX = "lottery_result"


def _normal_two_sided_p(z: float) -> float:
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2))


def _chi2_survival(x: float, df: int) -> float:
    """Approximate chi-square survival function P(X >= x) via Wilson-Hilferty."""
    if df < 1:
        return 1.0
    if x <= 0:
        return 1.0
    z = ((x / df) ** (1.0 / 3.0) - (1.0 - 2.0 / (9.0 * df))) / math.sqrt(2.0 / (9.0 * df))
    return 0.5 * math.erfc(z / math.sqrt(2))


class ResultDisplay:
    """Displays draw results, computes fairness report and saves TXT reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results: dict) -> None:
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: [dict(w) for w in winners]
                         for name, winners in results.items()}

    def has_results(self) -> bool:
        return bool(self._results)

    # ---------------------------------------------------------- console output
    def display_results(self) -> None:
        """Print winners grouped by prize with per-prize colours."""
        if not self._results:
            print("暂无抽奖结果。")
            return

        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {name}（{len(winners)}人）==={reset}")
            if not winners:
                print(f"{color}  （无中奖者：抽奖已终止或候选人不足）{reset}")
            for position, winner in enumerate(winners, start=1):
                print(f"{color}  {position}. {self._format_winner(winner)}{reset}")
            print()

    def display_fairness_report(self, employees: list) -> None:
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    # ------------------------------------------------------------ report/file
    def generate_report_content(self, employees: list) -> str:
        """Return the full plain-text report content (results + fairness)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "== Draw Results ==",
        ]
        lines.extend(self._result_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees: list) -> str:
        """Save the draw results and fairness report as a timestamped TXT file.

        File name format: lottery_result_YYYYMMDD_HHMMSS.txt, written to the
        current working directory. Returns the path of the saved file.
        """
        content = self.generate_report_content(employees)
        while True:
            name = self._file_utils.build_timestamped_name(REPORT_PREFIX)
            path = os.path.abspath(name)
            if not os.path.exists(path):
                return self._file_utils.write_text(path, content)
            time.sleep(0.25)

    # -------------------------------------------------------------- helpers
    @staticmethod
    def _department(employee_id: str) -> str:
        return employee_id[:2]

    def _format_winner(self, winner: dict) -> str:
        return (f"{winner['name']} | ID: {winner['employee_id']} | "
                f"Dept: {self._department(winner['employee_id'])} | "
                f"Points: {winner['score']} | Tenure: {winner['tenure']} months")

    def _result_lines(self) -> list:
        if not self._results:
            return ["No draw results available."]
        lines = []
        for name, winners in self._results.items():
            lines.append(f"[{name}] winners: {len(winners)}")
            if not winners:
                lines.append("  (no winners)")
            for position, winner in enumerate(winners, start=1):
                lines.append(f"  {position}. {self._format_winner(winner)}")
            lines.append("")
        return lines

    def _unique_winners(self) -> list:
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _fairness_lines(self, employees: list) -> list:
        lines = ["== Fairness Report =="]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        n = len(winners)
        if n == 0:
            lines.append("No winners to evaluate.")
            return lines

        total = len(employees)
        all_scores = [e["score"] for e in employees]
        population_mean = sum(all_scores) / total
        population_std = math.sqrt(
            sum((x - population_mean) ** 2 for x in all_scores) / total)
        winner_mean = sum(w["score"] for w in winners) / n

        lines.append(f"Overall mean participation points: {population_mean:.2f} (N={total})")
        lines.append(f"Winners mean participation points: {winner_mean:.2f} (n={n})")

        # Test 1: z-test of winners' mean points against the overall mean.
        if n < 2 or population_std == 0:
            mean_ok = True
            lines.append("Mean-points z-test: skipped (insufficient sample size or variance).")
        else:
            z = (winner_mean - population_mean) / (population_std / math.sqrt(n))
            p_mean = _normal_two_sided_p(z)
            mean_ok = p_mean >= SIGNIFICANCE_LEVEL
            lines.append(f"Mean-points z-test: z={z:.3f}, two-sided p-value={p_mean:.4f}")

        # Test 2: chi-square goodness-of-fit of department winner counts.
        staff_counts = Counter(self._department(e["employee_id"]) for e in employees)
        winner_counts = Counter(self._department(w["employee_id"]) for w in winners)
        chi2 = 0.0
        low_expected = 0
        lines.append("Department comparison (winner ratio vs. department proportion):")
        lines.append(f"  {'Dept':<6}{'Staff%':>10}{'Winner%':>10}{'Expected':>10}{'Observed':>10}")
        for dept in sorted(staff_counts):
            share = staff_counts[dept] / total
            expected = n * share
            observed = winner_counts.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            if expected < 5:
                low_expected += 1
            lines.append(
                f"  {dept:<6}{share * 100:>9.2f}%{observed / n * 100:>9.2f}%"
                f"{expected:>10.2f}{observed:>10d}")

        df = len(staff_counts) - 1
        if df >= 1:
            p_dept = _chi2_survival(chi2, df)
            lines.append(f"Chi-square goodness-of-fit: chi2={chi2:.3f}, df={df}, p-value={p_dept:.4f}")
        else:
            p_dept = 1.0
            lines.append("Chi-square test: skipped (only one department).")
        if low_expected:
            lines.append(f"Note: {low_expected} department(s) have expected count < 5; "
                         f"the chi-square approximation is less reliable.")

        dept_ok = p_dept >= SIGNIFICANCE_LEVEL
        lines.append("Note: points/tenure weighting is expected to raise the winners' mean; "
                     "a significant mean deviation may be by design.")
        if mean_ok and dept_ok:
            lines.append("Result mark: PASS - the results look reasonable "
                         "(no statistically significant deviation at alpha=0.05).")
        else:
            lines.append("Result mark: FAIL - the results do not look reasonable "
                         "(statistically significant deviation detected at alpha=0.05; "
                         "review the weighting rules and sample size).")
        return lines
