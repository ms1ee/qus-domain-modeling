"""Result presentation, fairness analysis and report generation."""

import datetime
import math
from collections import Counter

from modules.employee_manager import get_department
from modules.statistics_utils import mean, chi_square_test
from utils.console import Color, colorize
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports."""

    # Stricter than 0.05 because two tests are combined; reduces false "not reasonable" marks.
    SIGNIFICANCE_LEVEL = 0.01
    MIN_EXPECTED_COUNT = 5
    PRIZE_COLORS = (Color.RED, Color.BLUE, Color.GREEN)
    RESULT_FILE_PREFIX = "lottery_result"

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (dict prize name -> list of employees), keeping prize order."""
        self._results = dict(results) if results else {}

    # ------------------------------------------------------------ public API
    def display_results(self):
        """Print the results grouped by prize with colors (First: red, Second: blue, Third: green)."""
        print("\n".join(self._result_lines(colored=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Plain-text content of the TXT file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Result",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the results and fairness report as lottery_result_YYYYmmdd_HHMMSS.txt; return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.write_timestamped_file(self.RESULT_FILE_PREFIX, content)

    # ------------------------------------------------------------ results
    def _result_lines(self, colored):
        if not self._results:
            return ["No draw results available. Please run the draw first."]
        lines = ["=== Draw Results ==="]
        for index, (prize_name, winners) in enumerate(self._results.items()):
            color = self.PRIZE_COLORS[index] if index < len(self.PRIZE_COLORS) else None
            if not colored:
                color = None
            heading = f"[{prize_name}] {len(winners)} winner(s)"
            lines.append("")
            lines.append(colorize(heading, color))
            if not winners:
                lines.append("  No winners (draw terminated for this prize).")
                continue
            lines.append(
                f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
                f"{'Points':>8}{'Tenure(m)':>11}"
            )
            for number, employee in enumerate(winners, start=1):
                row = (
                    f"  {number:<5}{employee['name']:<16}{str(employee['employee_id']):<14}"
                    f"{get_department(employee['employee_id']):<6}"
                    f"{employee['score']:>8}{employee['tenure']:>11}"
                )
                lines.append(colorize(row, color))
        return lines

    # ------------------------------------------------------------ statistics
    @staticmethod
    def _population_stdev(values):
        m = mean(values)
        return math.sqrt(sum((v - m) ** 2 for v in values) / len(values))

    @staticmethod
    def _z_test_mean(sample, mu, sigma):
        """Two-sided one-sample Z-test of the sample mean against mu with known sigma.

        Returns (z statistic, two-sided p-value).
        """
        n = len(sample)
        sample_mean = mean(sample)
        if sigma == 0:
            if sample_mean == mu:
                return 0.0, 1.0
            return (float("inf") if sample_mean > mu else float("-inf")), 0.0
        z_stat = (sample_mean - mu) / (sigma / math.sqrt(n))
        p_value = math.erfc(abs(z_stat) / math.sqrt(2.0))
        return z_stat, p_value

    # ------------------------------------------------------------ fairness
    def _unique_winners(self):
        unique = {}
        for winners in self._results.values():
            for winner in winners:
                unique.setdefault(winner["employee_id"], winner)
        return list(unique.values())

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            lines.extend(self._marking_lines("INCONCLUSIVE", reasonable=None))
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            lines.extend(self._marking_lines("INCONCLUSIVE", reasonable=None))
            return lines

        total = len(employees)
        lines.append(f"Total employees: {total}; unique winners: {len(winners)}")
        checks = []

        # 1) Participation points: winners' mean vs overall mean (Z-test)
        all_scores = [e["score"] for e in employees]
        population_mean = mean(all_scores)
        population_sigma = self._population_stdev(all_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = mean(winner_scores)
        lines.append("[Participation points - Z-test]")
        lines.append(f"  Overall mean: {population_mean:.2f}; winners' mean: {winner_mean:.2f}")
        lines.append(f"  Overall standard deviation (sigma): {population_sigma:.4f}")
        z_stat, z_p = self._z_test_mean(winner_scores, population_mean, population_sigma)
        score_ok = z_p >= self.SIGNIFICANCE_LEVEL
        checks.append(score_ok)
        lines.append(f"  Z-test: z = {z_stat:.4f}, two-sided p-value = {z_p:.4f}")
        lines.append(
            "  Result: " + (
                "PASS - no significant difference from the overall mean"
                if score_ok else "FAIL - significantly different from the overall mean"
            )
        )

        # 2) Department ratios: winner shares vs department proportions (Chi-squared test)
        dept_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        winner_total = len(winners)
        lines.append("[Department ratios - Chi-squared test]")
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Dept %':>10}{'Winners':>10}{'Win %':>10}"
        )
        observed = []
        expected = []
        for dept in sorted(dept_counts):
            headcount = dept_counts[dept]
            wins = winner_counts.get(dept, 0)
            dept_share = headcount / total
            win_share = wins / winner_total
            observed.append(wins)
            expected.append(winner_total * dept_share)
            lines.append(
                f"  {dept:<6}{headcount:>10}{dept_share * 100:>9.2f}%"
                f"{wins:>10}{win_share * 100:>9.2f}%"
            )

        chi_result = chi_square_test(observed, expected)
        if chi_result is None:
            lines.append("  Chi-squared test not applicable (only one department).")
        else:
            chi2, df, chi_p = chi_result
            dept_ok = chi_p >= self.SIGNIFICANCE_LEVEL
            checks.append(dept_ok)
            lines.append(
                f"  Chi-squared test: chi2 = {chi2:.4f}, df = {df}, p-value = {chi_p:.4f}"
            )
            if min(expected) < self.MIN_EXPECTED_COUNT:
                lines.append("  Note: some expected counts are below 5; the test is approximate.")
            lines.append(
                "  Result: " + (
                    "PASS - winner distribution is consistent with department proportions"
                    if dept_ok else
                    "FAIL - winner distribution deviates from department proportions"
                )
            )

        # 3) Automatic marking of the lottery result
        lines.append("")
        if not checks:
            lines.extend(self._marking_lines("INCONCLUSIVE", reasonable=None))
            lines.append("Verdict: INCONCLUSIVE (insufficient data for statistical tests)")
        elif all(checks):
            lines.extend(self._marking_lines("PASS", reasonable=True))
            lines.append("Verdict: the results are reasonable (no statistically significant deviation detected)")
        else:
            lines.extend(self._marking_lines("FAIL", reasonable=False))
            lines.append("Verdict: the results are not reasonable (statistically significant deviation detected)")
        lines.append(
            "Note: points- or tenure-based weighting favors higher values by design, "
            "so deviations are expected under those rules."
        )
        return lines

    @staticmethod
    def _marking_lines(marking, reasonable):
        if reasonable is None:
            return [f"Randomness marking: {marking} - result could not be marked as reasonable or not reasonable"]
        if reasonable:
            return [f"Randomness marking: {marking} - result is marked as reasonable"]
        return [f"Randomness marking: {marking} - result is marked as not reasonable"]
