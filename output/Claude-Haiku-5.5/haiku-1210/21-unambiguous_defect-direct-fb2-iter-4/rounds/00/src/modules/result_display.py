"""Result presentation, fairness analysis and report generation."""

import datetime
from collections import Counter

from modules.employee_manager import get_department
from modules.statistics_utils import mean, one_sample_t_test, chi_square_test
from utils.console import Color, colorize
from utils.file_utils import FileUtils


class ResultDisplay:
    """Displays draw results and fairness reports."""

    SIGNIFICANCE_LEVEL = 0.05
    MIN_EXPECTED_COUNT = 5
    PRIZE_COLORS = (Color.RED, Color.BLUE, Color.GREEN)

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
        """Plain-text content of the TXT report."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.write_timestamped_file("lottery_report", content)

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
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        total = len(employees)
        lines.append(f"Total employees: {total}; unique winners: {len(winners)}")
        verdict_inputs = []

        # 1) Participation points: winners' mean vs overall mean (one-sample t-test)
        population_mean = mean([e["score"] for e in employees])
        winner_scores = [w["score"] for w in winners]
        winner_mean = mean(winner_scores)
        lines.append("[Participation points]")
        lines.append(f"  Overall mean: {population_mean:.2f}; winners' mean: {winner_mean:.2f}")
        t_result = one_sample_t_test(winner_scores, population_mean)
        if t_result is None:
            lines.append("  t-test not applicable (at least 2 unique winners required).")
        else:
            t_stat, df, p_value = t_result
            score_ok = p_value >= self.SIGNIFICANCE_LEVEL
            verdict_inputs.append(score_ok)
            lines.append(
                f"  One-sample t-test: t = {t_stat:.4f}, df = {df}, p-value = {p_value:.4f}"
            )
            lines.append(
                "  Result: " + (
                    "no significant difference from the overall mean"
                    if score_ok else "significantly different from the overall mean"
                )
            )

        # 2) Department ratios: winner shares vs department proportions (chi-square)
        dept_counts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_counts = Counter(get_department(w["employee_id"]) for w in winners)
        winner_total = len(winners)
        lines.append("[Department ratios]")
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
            lines.append("  Chi-square test not applicable (only one department).")
        else:
            chi2, df, p_value = chi_result
            dept_ok = p_value >= self.SIGNIFICANCE_LEVEL
            verdict_inputs.append(dept_ok)
            lines.append(
                f"  Chi-square goodness-of-fit: chi2 = {chi2:.4f}, df = {df}, p-value = {p_value:.4f}"
            )
            if min(expected) < self.MIN_EXPECTED_COUNT:
                lines.append("  Note: some expected counts are below 5; the test is approximate.")
            lines.append(
                "  Result: " + (
                    "winner distribution is consistent with department proportions"
                    if dept_ok else "winner distribution deviates from department proportions"
                )
            )

        # 3) Overall verdict
        if not verdict_inputs:
            verdict = "INCONCLUSIVE (insufficient data for statistical tests)"
        elif all(verdict_inputs):
            verdict = "REASONABLE (no statistically significant deviation detected)"
        else:
            verdict = "REVIEW NEEDED (statistically significant deviation detected)"
        lines.append("")
        lines.append(f"Verdict: {verdict}")
        lines.append(
            "Note: points- or tenure-based weighting favors higher values by design, "
            "so deviations are expected under those rules."
        )
        return lines
