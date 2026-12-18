"""Result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
# Position-based colours: first prize red, second blue, third green, others default.
PRIZE_COLORS = ("\033[91m", "\033[94m", "\033[92m")


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self, file_utils=None):
        self._results = {}
        self._file_utils = file_utils or FileUtils()

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def set_results(self, results):
        """Store draw results (as returned by LotteryEngine.execute_lottery)."""
        self._results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def display_results(self, use_color=True):
        """Print winners grouped by prize with colour coding by prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            for position, employee in enumerate(winners, start=1):
                print(
                    f"{color}  {position}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {self._department(employee)} | Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months{reset}"
                )
            print()

    def generate_results_content(self):
        """Plain-text draw results (no colour codes)."""
        lines = ["Draw Results", "=" * 60]
        if not self._results:
            lines.append("No draw results available.")
            return "\n".join(lines) + "\n"
        for prize_name, winners in self._results.items():
            lines.append(f"{prize_name} ({len(winners)} winner(s))")
            if not winners:
                lines.append("  (no winners)")
            for position, employee in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {employee['name']} | ID: {employee['employee_id']} | "
                    f"Dept: {self._department(employee)} | Points: {employee['score']} | "
                    f"Tenure: {employee['tenure']} months"
                )
            lines.append("")
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    @staticmethod
    def _normal_cdf(x):
        return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))

    def _z_test(self, population_scores, winner_scores):
        """Two-sided Z-test: winners' mean points vs overall mean points."""
        n_pop = len(population_scores)
        n_win = len(winner_scores)
        pop_mean = sum(population_scores) / n_pop
        variance = sum((value - pop_mean) ** 2 for value in population_scores) / n_pop
        std = math.sqrt(variance)
        win_mean = sum(winner_scores) / n_win

        if std == 0:
            z_value = 0.0
            p_value = 1.0
        else:
            z_value = (win_mean - pop_mean) / (std / math.sqrt(n_win))
            p_value = 2.0 * (1.0 - self._normal_cdf(abs(z_value)))
        return {
            "population_mean": pop_mean,
            "population_std": std,
            "winner_mean": win_mean,
            "z": z_value,
            "p": p_value,
        }

    def generate_fairness_content(self, employees):
        """Text of the fairness report."""
        lines = ["Fairness Report", "=" * 60]
        winners = self._unique_winners()
        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return "\n".join(lines) + "\n"
        if not winners:
            lines.append("No winners available for fairness analysis.")
            return "\n".join(lines) + "\n"

        population_scores = [employee["score"] for employee in employees]
        winner_scores = [winner["score"] for winner in winners]
        test = self._z_test(population_scores, winner_scores)

        lines.append("1. Participation points: winners vs overall (Z-test)")
        lines.append(f"   Total employees: {len(employees)}")
        lines.append(f"   Unique winners: {len(winners)}")
        lines.append(f"   Overall mean points: {test['population_mean']:.2f}")
        lines.append(f"   Winners' mean points: {test['winner_mean']:.2f}")
        lines.append(f"   Z statistic: {test['z']:.4f}")
        lines.append(f"   Two-sided p-value: {test['p']:.4f}")
        if test["p"] < self.SIGNIFICANCE_LEVEL:
            lines.append(
                f"   Conclusion: significant difference at alpha={self.SIGNIFICANCE_LEVEL} "
                "(winners' points deviate from the overall mean)."
            )
        else:
            lines.append(
                f"   Conclusion: no significant difference at alpha={self.SIGNIFICANCE_LEVEL} "
                "(consistent with random selection)."
            )
        lines.append("")

        lines.append("2. Department winner ratios vs department proportions")
        lines.append("   Dept | Headcount | Dept share | Winners | Winner share | Difference")
        population_counts = Counter(self._department(employee) for employee in employees)
        winner_counts = Counter(self._department(winner) for winner in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        for dept in sorted(population_counts):
            headcount = population_counts[dept]
            dept_share = headcount / total_employees
            win_count = winner_counts.get(dept, 0)
            win_share = win_count / total_winners
            difference = win_share - dept_share
            lines.append(
                f"   {dept:>4} | {headcount:>9} | {dept_share * 100:>9.2f}% | "
                f"{win_count:>7} | {win_share * 100:>11.2f}% | {difference * 100:>+9.2f}%"
            )
        lines.append("")
        return "\n".join(lines) + "\n"

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print(self.generate_fairness_content(employees))

    # ------------------------------------------------------------------
    # Report files
    # ------------------------------------------------------------------
    def generate_report_content(self, employees):
        """Full TXT content: header, draw results and fairness report."""
        header = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        return (
            "\n".join(header)
            + "\n"
            + self.generate_results_content()
            + "\n"
            + self.generate_fairness_content(employees)
        )

    def save_report(self, employees):
        """Save the full report as a TXT file and return its path."""
        path = self._file_utils.build_output_path("lottery_report")
        return self._file_utils.write_text(path, self.generate_report_content(employees))

    def save_results(self):
        """Save only the draw results as a TXT file and return its path."""
        path = self._file_utils.build_output_path("lottery_results")
        return self._file_utils.write_text(path, self.generate_results_content())
