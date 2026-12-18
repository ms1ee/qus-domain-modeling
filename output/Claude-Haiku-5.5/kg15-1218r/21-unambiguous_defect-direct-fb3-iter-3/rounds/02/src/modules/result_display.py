"""Result presentation, fairness verification and report generation."""

import datetime
import statistics

from utils.console import colorize, prize_color
from utils.file_utils import FileUtils
from utils.stats import chi_square_p_value, mean, z_test_mean

SIGNIFICANCE_LEVEL = 0.05
REPORT_FILE_PREFIX = "lottery_result"
TABLE_HEADER = (f"{'No.':>3}  {'Name':<10}  {'Employee ID':<12}  {'Dept':<6}  "
                f"{'Points':>6}  {'Tenure(m)':>9}")


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = dict(results) if results else {}

    def has_results(self):
        return bool(self._results)

    def display_results(self):
        """Print winners grouped by prize with colors per prize position."""
        for line in self._results_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report (English)."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content: draw results and fairness report."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {now}",
            f"Total employees: {len(employees)}",
            "",
            "=== Draw Results ===",
        ]
        lines.extend(self._results_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to a timestamped TXT file and return its path.

        File name format: lottery_result_YYYYMMDD_HHMMSS.txt
        """
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped(REPORT_FILE_PREFIX, content)

    # ----- internal helpers -------------------------------------------------

    @staticmethod
    def _format_row(index, emp):
        dept = emp["employee_id"][:2]
        return (f"{index:>3}  {emp['name']:<10}  {emp['employee_id']:<12}  {dept:<6}  "
                f"{emp['score']:>6}  {emp['tenure']:>9}")

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _results_lines(self, colored):
        if not self._results:
            return ["No draw results available."]
        lines = []
        for position, (name, winners) in enumerate(self._results.items()):
            color = prize_color(position) if colored else None
            lines.append(colorize(f"[{name}] - {len(winners)} winner(s)", color))
            if not winners:
                lines.append(colorize("  No winners (draw terminated: insufficient candidates).",
                                      color))
            else:
                lines.append(colorize(TABLE_HEADER, color))
                for index, emp in enumerate(winners, start=1):
                    lines.append(colorize(self._format_row(index, emp), color))
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data; the fairness report is unavailable.")
            return lines
        winners = self._unique_winners()
        if not winners:
            lines.append("No winners recorded; the fairness report is unavailable.")
            return lines

        population_size = len(employees)
        winner_size = len(winners)
        population_scores = [emp["score"] for emp in employees]
        population_mean = mean(population_scores)
        population_std = statistics.pstdev(population_scores)
        winner_scores = [emp["score"] for emp in winners]
        winner_mean = mean(winner_scores)
        lines.append(f"Population: {population_size} employees, "
                     f"mean participation points = {population_mean:.2f}")
        lines.append(f"Winners: {winner_size} unique winner(s), "
                     f"mean participation points = {winner_mean:.2f}")
        lines.append("")

        # Test 1: Z-test on participation points (winners' mean vs. population mean)
        lines.append("[Test 1] Z-test: winners' mean points vs. population mean")
        lines.append("  H0: the mean participation points of winners equal the population mean")
        lines.append(f"  Population standard deviation (sigma) = {population_std:.4f}")
        test1 = z_test_mean(winner_scores, population_mean, population_std)
        p_mean = None
        if test1 is None:
            lines.append("  Result: INCONCLUSIVE (no winners)")
        else:
            z_stat, p_mean = test1
            lines.append(f"  z = {z_stat:.4f}, two-sided p-value = {p_mean:.4f}")
            if p_mean >= SIGNIFICANCE_LEVEL:
                lines.append("  Result: consistent with the population mean")
            else:
                lines.append("  Result: significant deviation from the population mean")
        lines.append("")

        # Test 2: Chi-squared goodness-of-fit on department winner ratios
        lines.append("[Test 2] Chi-squared test: department winner ratios "
                     "vs. headcount proportions")
        lines.append("  H0: winners' department distribution matches headcount proportions")
        pop_counts = self._department_counts(employees)
        win_counts = self._department_counts(winners)
        chi2 = 0.0
        small_expected = False
        rows = []
        for dept in sorted(pop_counts):
            expected = winner_size * pop_counts[dept] / population_size
            observed = win_counts.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            if expected < 5:
                small_expected = True
            rows.append((dept, pop_counts[dept], observed))
        df2 = len(pop_counts) - 1
        p_dept = chi_square_p_value(chi2, df2)
        if p_dept is None:
            lines.append("  Result: INCONCLUSIVE (at least 2 departments are required)")
        else:
            lines.append(f"  chi2 = {chi2:.4f}, df = {df2}, p-value = {p_dept:.4f}")
            if p_dept >= SIGNIFICANCE_LEVEL:
                lines.append("  Result: winner distribution consistent with department proportions")
            else:
                lines.append("  Result: winner distribution deviates from department proportions")
            if small_expected:
                lines.append("  Note: some expected counts are below 5; "
                             "the chi-squared approximation may be less accurate.")
        lines.append("")

        lines.append("Department breakdown:")
        lines.append(f"  {'Dept':<6}{'Headcount':>10}{'Headcount%':>12}"
                     f"{'Winners':>9}{'Winner%':>10}")
        for dept, headcount, won in rows:
            lines.append(f"  {dept:<6}{headcount:>10}{headcount / population_size * 100:>11.2f}%"
                         f"{won:>9}{won / winner_size * 100:>9.2f}%")
        lines.append("")

        # Randomness Automatic Marking
        if test1 is None or p_mean is None or p_dept is None:
            mark = "INCONCLUSIVE"
            detail = "insufficient sample size; results not marked"
        elif p_mean >= SIGNIFICANCE_LEVEL and p_dept >= SIGNIFICANCE_LEVEL:
            mark = "REASONABLE"
            detail = "no significant deviation at alpha = 0.05"
        else:
            mark = "NOT REASONABLE"
            detail = "significant deviation at alpha = 0.05; flagged for review"
        lines.append(f"Randomness Automatic Marking: {mark} ({detail})")
        lines.append(f"Result marked as: {mark.title()}")
        lines.append("Note: under points-based or tenure-based weighting, a higher mean "
                     "is expected by design.")
        return lines

    @staticmethod
    def _department_counts(people):
        counts = {}
        for emp in people:
            dept = emp["employee_id"][:2]
            counts[dept] = counts.get(dept, 0) + 1
        return counts
