"""Result presentation, fairness verification and report generation."""

import datetime
import math
import os
from collections import Counter

from utils.file_utils import FileUtils

RESET = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # red, blue, green; others use default
SIGNIFICANCE_LEVEL = 0.05


def _mean(values):
    return sum(values) / len(values)


def _sample_stdev(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = _mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def _normal_two_sided_p(z):
    """Two-sided p-value for a standard normal statistic: 2 * (1 - Phi(|z|))."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _gammainc_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if a <= 0:
        raise ValueError("a must be positive")
    log_prefix = -x + a * math.log(x) - math.lgamma(a)

    if x < a + 1.0:
        # Series expansion for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)

    # Continued fraction for Q(a, x)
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
        if abs(delta - 1.0) < 1e-15:
            break
    return min(1.0, math.exp(log_prefix) * h)


def _chi2_survival(x, df):
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    return _gammainc_upper_regularized(df / 2.0, x / 2.0)


def _dept_of(employee):
    return employee["employee_id"][:2]


class ResultDisplay:
    """Displays draw results, fairness reports and saves them to TXT files."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """results: as returned by LotteryEngine.execute_lottery (ordered by prize)."""
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        print("\n".join(self._result_lines(color=True)))

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full text content of the TXT report file."""
        now = datetime.datetime.now()
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now:%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._result_lines(color=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees, now=now))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report TXT file in the current directory and return its absolute path."""
        now = datetime.datetime.now()
        content = self.generate_report_content(employees)
        filename = self._file_utils.generate_report_filename(now)
        path = os.path.abspath(filename)
        self._file_utils.write_text(path, content)
        return path

    # ----- internal helpers -----

    def _result_lines(self, color):
        lines = ["=" * 70, "LOTTERY RESULTS", "=" * 70]
        if not self._results:
            lines.append("No draw results available.")
            return lines

        for position, (prize_name, winners) in enumerate(self._results.items()):
            group = [f"--- {prize_name} ({len(winners)} winner(s)) ---"]
            if not winners:
                group.append("  No winners.")
            else:
                group.append(
                    f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}"
                    f"{'Points':<9}{'Tenure(m)':<10}"
                )
                for index, employee in enumerate(winners, start=1):
                    group.append(
                        f"  {index:<5}{str(employee['name']):<16}"
                        f"{str(employee['employee_id']):<14}{_dept_of(employee):<6}"
                        f"{str(employee['score']):<9}{str(employee['tenure']):<10}"
                    )

            if color and position < len(PRIZE_COLORS):
                code = PRIZE_COLORS[position]
                group = [f"{code}{line}{RESET}" for line in group]
            lines.extend(group)
            lines.append("")
        return lines

    @staticmethod
    def _unique_winners(results):
        seen = set()
        winners = []
        for prize_winners in (results or {}).values():
            for employee in prize_winners:
                if employee["employee_id"] not in seen:
                    seen.add(employee["employee_id"])
                    winners.append(employee)
        return winners

    def _fairness_lines(self, employees, now=None):
        employees = list(employees or [])
        winners = self._unique_winners(self._results)

        lines = ["=" * 70, "FAIRNESS REPORT", "=" * 70]
        lines.append(f"Total employees: {len(employees)}")
        lines.append(f"Total winners: {len(winners)}")
        lines.append("")

        if not employees:
            lines.append("No employee data available for fairness analysis.")
            return lines
        if not winners:
            lines.append("No winners available for fairness analysis.")
            return lines

        # Z-test on participation points
        all_scores = [e["score"] for e in employees]
        overall_mean = _mean(all_scores)
        sigma = _sample_stdev(all_scores)
        winner_scores = [w["score"] for w in winners]
        winner_mean = _mean(winner_scores)
        n = len(winners)

        lines.append("[1] Z-test: mean participation points of winners vs. overall mean")
        lines.append(f"  Overall mean points: {overall_mean:.4f}")
        lines.append(f"  Winners mean points: {winner_mean:.4f}")
        if sigma == 0 or len(employees) < 2:
            z = 0.0
            p_value = 1.0
            lines.append("  Standard deviation is zero; the Z-test is degenerate.")
        else:
            z = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
            p_value = _normal_two_sided_p(z)
        lines.append(f"  Z = {z:.4f}, p-value = {p_value:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_value)}")
        lines.append("")

        # Chi-square test on department winner ratios
        total = len(employees)
        population = Counter(_dept_of(e) for e in employees)
        won = Counter(_dept_of(w) for w in winners)
        chi2 = 0.0
        lines.append("[2] Chi-square test: department winner ratios vs. department proportions")
        lines.append(
            f"  {'Dept':<6}{'Headcount':<11}{'Proportion':<12}{'Winners':<9}"
            f"{'Win ratio':<11}{'Expected':<10}"
        )
        for dept in sorted(population):
            count = population[dept]
            proportion = count / total
            expected = n * proportion
            observed = won.get(dept, 0)
            win_ratio = observed / n
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"  {dept:<6}{count:<11}{proportion:<12.4f}{observed:<9}"
                f"{win_ratio:<11.4f}{expected:<10.4f}"
            )

        df = len(population) - 1
        if df < 1:
            p_value = 1.0
            lines.append("  Only one department present; the Chi-square test is degenerate.")
        else:
            p_value = _chi2_survival(chi2, df)
        lines.append(f"  chi2 = {chi2:.4f}, df = {df}, p-value = {p_value:.4f}")
        lines.append(f"  Conclusion: {self._conclusion(p_value)}")
        lines.append("=" * 70)
        return lines

    @staticmethod
    def _conclusion(p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return "Statistically consistent with randomness"
        return "Statistically inconsistent with randomness (p <= 0.05)"
