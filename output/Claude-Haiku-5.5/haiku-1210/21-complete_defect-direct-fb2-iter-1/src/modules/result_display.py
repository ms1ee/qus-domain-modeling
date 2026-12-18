"""Result presentation, fairness verification and report generation."""

import datetime
import os
from collections import Counter
from statistics import pstdev

from modules.employee_manager import get_department
from utils.file_utils import FileUtils
from utils.stats import chi_squared_goodness_of_fit, mean, two_sided_p_value

RESET_CODE = "\033[0m"
PRIZE_COLOR_CODES = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green
SIGNIFICANCE_LEVEL = 0.05


def _enable_ansi_on_windows():
    if os.name == "nt":
        os.system("")


def _z_test_against_population(sample_values, population_values):
    """One-sample Z-test of the sample mean against the full population.

    The employee list is the complete population, so the population standard
    deviation (pstdev) is used as sigma: Z = (mean_s - mean_p) / (sigma / sqrt(n)).
    Returns (z_statistic, two_sided_p_value).
    """
    n = len(sample_values)
    population_mean = mean(population_values)
    sigma = pstdev(population_values)
    if sigma == 0:
        return 0.0, 1.0
    z_value = (mean(sample_values) - population_mean) / (sigma / n ** 0.5)
    return z_value, two_sided_p_value(z_value)


class ResultDisplay:
    """Displays draw results, fairness reports, and saves TXT reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results: {prize name: [winner employees]} in draw order."""
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with colors (1st red, 2nd blue, 3rd green)."""
        _enable_ansi_on_windows()
        print("\n" + "\n".join(self._result_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content."""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {timestamp}",
            "",
            "DRAW RESULTS",
            "=" * 60,
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a TXT file and return its absolute path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("lottery_result", ".txt")
        return self._file_utils.write_text(path, content)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available."]

        lines = []
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = ""
            if colored and index < len(PRIZE_COLOR_CODES):
                color = PRIZE_COLOR_CODES[index]

            block = [f"=== {prize_name} ({len(winners)} winner(s)) ==="]
            if not winners:
                block.append("  No winners.")
            else:
                block.append(
                    f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<8}"
                    f"{'Points':>8}{'Tenure(m)':>11}"
                )
                for position, winner in enumerate(winners, start=1):
                    block.append(
                        f"  {position:<5}{winner['name']:<16}{winner['employee_id']:<14}"
                        f"{get_department(winner['employee_id']):<8}"
                        f"{winner['score']:>8}{winner['tenure']:>11}"
                    )

            if color:
                block = [f"{color}{text}{RESET_CODE}" for text in block]
            lines.extend(block)
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        lines = ["FAIRNESS REPORT", "=" * 60]

        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners recorded; fairness analysis is unavailable.")
            return lines

        population_scores = [e["score"] for e in employees]
        winner_scores = [w["score"] for w in winners]
        z_value, p_value = _z_test_against_population(winner_scores, population_scores)

        lines.append("1. Z-Test: participation points of winners vs. overall mean")
        lines.append(f"   Total employees: {len(employees)}")
        lines.append(f"   Unique winners: {len(winners)}")
        lines.append(f"   Mean points of winners: {mean(winner_scores):.4f}")
        lines.append(f"   Mean points of all employees: {mean(population_scores):.4f}")
        lines.append(f"   Z statistic: {z_value:.4f}")
        lines.append(f"   Two-sided p-value: {p_value:.4f}")
        if p_value < SIGNIFICANCE_LEVEL:
            conclusion = "Significant difference detected (p < 0.05)."
        else:
            conclusion = "No significant difference detected (p >= 0.05)."
        lines.append(f"   Conclusion: {conclusion}")
        lines.append("")

        lines.append("2. Department-wise winner ratios vs. department proportions")
        lines.append(
            f"   {'Dept':<8}{'Headcount':>10}{'Dept %':>10}{'Winners':>10}{'Winner %':>11}"
        )
        dept_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        total_employees = len(employees)
        total_winners = len(winners)
        observed = []
        expected_props = []
        for dept in sorted(dept_counts):
            headcount = dept_counts[dept]
            dept_share = headcount / total_employees
            won = winner_counts.get(dept, 0)
            winner_share = won / total_winners
            observed.append(won)
            expected_props.append(dept_share)
            lines.append(
                f"   {dept:<8}{headcount:>10}{dept_share * 100:>9.2f}%"
                f"{won:>10}{winner_share * 100:>10.2f}%"
            )
        lines.append("")

        chi2_stat, chi2_p, df = chi_squared_goodness_of_fit(observed, expected_props)
        lines.append("3. Chi-squared Test: department winners vs. department proportions")
        lines.append(f"   Degrees of freedom: {df}")
        lines.append(f"   Chi-squared statistic: {chi2_stat:.4f}")
        lines.append(f"   p-value: {chi2_p:.4f}")
        if chi2_p < SIGNIFICANCE_LEVEL:
            conclusion = "Winner distribution differs from department proportions (p < 0.05)."
        else:
            conclusion = "No significant deviation from department proportions (p >= 0.05)."
        lines.append(f"   Conclusion: {conclusion}")
        return lines
