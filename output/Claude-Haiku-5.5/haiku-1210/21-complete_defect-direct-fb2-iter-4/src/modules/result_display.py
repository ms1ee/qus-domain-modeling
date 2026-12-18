"""Result presentation, fairness analysis, and report generation."""

import math
import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
# Prize position colors: First Prize red, Second Prize blue, Third Prize green, others default.
POSITION_COLORS = ["\033[91m", "\033[94m", "\033[92m"]


def _department(employee_id):
    return employee_id[:2]


def _gammainc_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(1000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-14:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))

    # Continued fraction (modified Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-14:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_p_value(statistic, degrees_of_freedom):
    """Upper-tail p-value of the chi-squared distribution."""
    return _gammainc_upper_regularized(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and produces fairness reports."""

    SIGNIFICANCE_LEVEL = 0.05

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in (results or {}).items()}

    def has_results(self):
        return bool(self._results)

    def display_results(self, use_color=True):
        """Print draw results grouped by prize, with colored headers per prize."""
        print("\n".join(self._results_lines(use_color=use_color)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full report text (draw results and fairness report) for TXT output."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
        ]
        lines.extend(self._results_lines(use_color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to lottery_results_YYYYMMDD_HHMMSS.txt and return its absolute path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_timestamped_text(
            FileUtils.RESULT_FILE_PREFIX, content
        )

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for winner in winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    unique.append(winner)
        return unique

    def _results_lines(self, use_color=True):
        if not self._results:
            return ["No draw results available."]

        lines = ["=== Draw Results ==="]
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = POSITION_COLORS[position] if use_color and position < len(POSITION_COLORS) else ""
            reset = RESET_COLOR if color else ""

            lines.append(f"{color}=== {prize_name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                lines.append(f"{color}  (no winners - draw not completed){reset}")
            else:
                header = (
                    f"  {'No.':<5}{'Name':<12}{'Employee ID':<14}"
                    f"{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}"
                )
                lines.append(f"{color}{header}{reset}")
                for index, winner in enumerate(winners, start=1):
                    lines.append(
                        f"{color}  {index:<5}{winner['name']:<12}{winner['employee_id']:<14}"
                        f"{_department(winner['employee_id']):<6}{winner['score']:<9}"
                        f"{winner['tenure']:<10}{reset}"
                    )
            lines.append("")
        return lines

    def _fairness_lines(self, employees):
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]

        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._unique_winners()
        if not winners:
            lines.append("No winners to evaluate.")
            return lines

        total = len(employees)
        lines.append(f"Total employees: {total}")
        lines.append(f"Unique winners: {len(winners)}")
        lines.append("")

        # 1. Z-test on participation points (winners vs. overall population).
        lines.append("1. Participation points: winners vs. overall mean (Z-test)")
        all_scores = [float(employee["score"]) for employee in employees]
        winner_scores = [float(winner["score"]) for winner in winners]
        overall_mean = statistics.fmean(all_scores)
        winner_mean = statistics.fmean(winner_scores)
        lines.append(f"   Overall mean points: {overall_mean:.4f}")
        lines.append(f"   Winners' mean points: {winner_mean:.4f}")

        sigma = statistics.pstdev(all_scores) if total >= 1 else 0.0
        if sigma == 0:
            lines.append("   Z-test cannot be computed (zero variance in participation points).")
        else:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(len(winners)))
            p_value = math.erfc(abs(z_value) / math.sqrt(2.0))
            lines.append(f"   Z statistic: {z_value:.4f}")
            lines.append(f"   p-value (two-sided): {p_value:.4f}")
            if p_value < self.SIGNIFICANCE_LEVEL:
                lines.append(
                    f"   Conclusion: winners' mean differs significantly from the overall mean "
                    f"(alpha = {self.SIGNIFICANCE_LEVEL})."
                )
            else:
                lines.append(
                    f"   Conclusion: no significant difference from the overall mean "
                    f"(alpha = {self.SIGNIFICANCE_LEVEL})."
                )
        lines.append("")

        # 2. Department-wise comparison with chi-squared goodness-of-fit test.
        lines.append("2. Department-wise winner ratios vs. department proportions")
        headcount = Counter(_department(employee["employee_id"]) for employee in employees)
        winner_counts = Counter(_department(winner["employee_id"]) for winner in winners)
        header = (
            f"   {'Dept':<6}{'Headcount':<11}{'Headcount%':<13}{'Winners':<9}"
            f"{'Winner%':<10}{'Win rate%':<11}{'Diff(pp)':<9}"
        )
        lines.append(header)
        lines.append("   " + "-" * (len(header) - 3))
        chi_square = 0.0
        for dept in sorted(headcount):
            count = headcount[dept]
            won = winner_counts.get(dept, 0)
            headcount_share = count / total * 100.0
            winner_share = won / len(winners) * 100.0
            win_rate = won / count * 100.0
            diff = winner_share - headcount_share
            expected = len(winners) * count / total
            if expected > 0:
                chi_square += (won - expected) ** 2 / expected
            lines.append(
                f"   {dept:<6}{count:<11}{headcount_share:<13.2f}{won:<9}"
                f"{winner_share:<10.2f}{win_rate:<11.2f}{diff:<+9.2f}"
            )
        lines.append("")

        degrees = len(headcount) - 1
        if degrees < 1:
            lines.append("   Chi-squared test cannot be computed (only one department).")
        else:
            chi_p = chi_square_p_value(chi_square, degrees)
            lines.append("   Chi-squared goodness-of-fit test (winners vs. department headcount):")
            lines.append(f"   Chi-squared statistic: {chi_square:.4f}")
            lines.append(f"   Degrees of freedom: {degrees}")
            lines.append(f"   p-value: {chi_p:.4f}")
            if chi_p < self.SIGNIFICANCE_LEVEL:
                lines.append(
                    f"   Conclusion: winner distribution differs significantly from department "
                    f"proportions (alpha = {self.SIGNIFICANCE_LEVEL})."
                )
            else:
                lines.append(
                    f"   Conclusion: no significant difference from department proportions "
                    f"(alpha = {self.SIGNIFICANCE_LEVEL})."
                )
        lines.append("")
        lines.append(
            "   Note: Winner% and Headcount% are shares of the winner pool and the workforce; "
            "Win rate% is the share of each department's own headcount that won."
        )
        return lines
