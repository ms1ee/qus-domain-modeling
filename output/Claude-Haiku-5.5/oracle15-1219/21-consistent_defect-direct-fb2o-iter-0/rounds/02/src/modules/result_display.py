"""Result presentation, fairness analysis and TXT report generation."""

import os
from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import (
    chi_square_statistic,
    chi2_survival,
    mean,
    population_std,
    z_test,
)


class ResultDisplay:
    """Displays draw results and fairness reports, and saves them to TXT."""

    RESET = "\033[0m"
    PRIZE_COLORS = {
        1: "\033[31m",  # First Prize: red
        2: "\033[34m",  # Second Prize: blue
        3: "\033[32m",  # Third Prize: green
    }
    SIGNIFICANCE = 0.05

    def __init__(self, file_utils=None) -> None:
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self._results = {}
        self._prize_order = []
        if os.name == "nt":
            os.system("")  # Enable ANSI escape sequences on Windows terminals.

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set_results(self, results) -> None:
        self._results = dict(results)
        self._prize_order = list(results.keys())

    def show_results(self) -> None:
        """Print winners grouped by prize with colors per prize rank."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees) -> None:
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees) -> str:
        lines = ["Cheng Qingdao District 1 Lottery Results", ""]
        lines.extend(self._result_lines(colored=False))
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees) -> str:
        content = self.generate_report_content(employees)
        return self._file_utils.save_text(content)

    # ------------------------------------------------------------------
    # Result section
    # ------------------------------------------------------------------
    def _all_winners(self):
        winners = []
        for name in self._prize_order:
            winners.extend(self._results.get(name, []))
        return winners

    def _result_lines(self, colored: bool):
        lines = ["", "=" * 78, "Draw Results", "=" * 78]
        if not self._prize_order:
            lines.append("No draw results available.")
            return lines

        for rank, name in enumerate(self._prize_order, 1):
            winners = self._results.get(name, [])
            color = self.PRIZE_COLORS.get(rank, "") if colored else ""
            reset = self.RESET if colored and color else ""
            lines.append("")
            lines.append(f"{color}[{name}] ({len(winners)} winner(s)){reset}")
            if not winners:
                lines.append(f"{color}  No winners.{reset}")
                continue
            header = (
                f"  {'No.':>4}  {'Name':<14} {'Employee ID':<12} "
                f"{'Dept':<6} {'Points':>8} {'Tenure(m)':>10}"
            )
            lines.append(f"{color}{header}{reset}")
            for idx, emp in enumerate(winners, 1):
                row = (
                    f"  {idx:>4}  {str(emp['name']):<14} {str(emp['employee_id']):<12} "
                    f"{str(emp['employee_id'])[:2]:<6} {emp['score']:>8} {emp['tenure']:>10}"
                )
                lines.append(f"{color}{row}{reset}")
        return lines

    # ------------------------------------------------------------------
    # Fairness section
    # ------------------------------------------------------------------
    def _fairness_lines(self, employees):
        lines = ["", "=" * 78, "Fairness Report", "=" * 78]
        winners = self._all_winners()
        if not employees or not winners:
            lines.append("No winners to analyze.")
            return lines

        # Z-test: mean participation points of winners vs. overall mean.
        scores = [float(e["score"]) for e in employees]
        pop_mean = mean(scores)
        pop_std = population_std(scores)
        win_scores = [float(w["score"]) for w in winners]
        win_mean = mean(win_scores)
        z, p_z = z_test(win_mean, len(win_scores), pop_mean, pop_std)

        lines.append("")
        lines.append("1. Participation points: winners vs. overall (Z-test)")
        lines.append(f"   Overall mean points : {pop_mean:.4f}  (std {pop_std:.4f})")
        lines.append(f"   Winners mean points : {win_mean:.4f}  (n = {len(win_scores)})")
        lines.append(f"   Z = {z:.4f},  p-value = {p_z:.4f}")
        lines.append(f"   Conclusion: {self._conclusion(p_z)}")

        # Chi-square: department winner ratios vs. department proportions.
        total = len(employees)
        pop_counts = Counter(str(e["employee_id"])[:2] for e in employees)
        win_counts = Counter(str(w["employee_id"])[:2] for w in winners)
        n_winners = len(winners)

        observed = []
        expected = []
        lines.append("")
        lines.append("2. Department winner ratios vs. department proportions (Chi-square test)")
        lines.append(
            f"   {'Dept':<6} {'Headcount':>10} {'Proportion':>11} "
            f"{'Winners':>8} {'Win ratio':>10} {'Expected':>10}"
        )
        for dept in sorted(pop_counts):
            count = pop_counts[dept]
            proportion = count / total
            exp = n_winners * proportion
            obs = win_counts.get(dept, 0)
            observed.append(obs)
            expected.append(exp)
            win_ratio = obs / n_winners
            lines.append(
                f"   {dept:<6} {count:>10} {proportion:>10.2%} "
                f"{obs:>8} {win_ratio:>9.2%} {exp:>10.2f}"
            )

        chi2, df = chi_square_statistic(observed, expected)
        p_chi = chi2_survival(chi2, df)
        lines.append("")
        lines.append(f"   chi2 = {chi2:.4f},  df = {df},  p-value = {p_chi:.4f}")
        lines.append(f"   Conclusion: {self._conclusion(p_chi)}")
        lines.append("")
        return lines

    def _conclusion(self, p_value: float) -> str:
        if p_value > self.SIGNIFICANCE:
            return "Statistically consistent with randomness"
        return "Not statistically consistent with randomness (p <= 0.05)"
