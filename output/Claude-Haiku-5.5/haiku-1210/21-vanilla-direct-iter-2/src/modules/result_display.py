"""Result presentation and fairness verification."""

import math
from collections import Counter
import statistics as stats_lib

from utils.file_utils import FileUtils


RESET_COLOR = "\033[0m"
PRIZE_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First: red, Second: blue, Third: green
SIGNIFICANCE_LEVEL = 0.05


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _sample_std(values):
    return stats_lib.stdev(values) if len(values) > 1 else 0.0


def _two_sided_normal_p(z):
    return math.erfc(abs(z) / math.sqrt(2.0))


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        # Series representation for P(a, x)
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p_val = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, 1.0 - p_val)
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
        if abs(delta - 1.0) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _chi_square_p(chi2, df):
    if df <= 0 or chi2 <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, chi2 / 2.0)


def _verdict(p_value):
    if p_value > SIGNIFICANCE_LEVEL:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results and generates the fairness report."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._results = {}

    def set_results(self, results):
        self._results = {name: [dict(w) for w in winners] for name, winners in results.items()}

    def has_results(self):
        return bool(self._results)

    @staticmethod
    def _department(employee_id):
        return employee_id[:2]

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    def display_results(self):
        """Print winners grouped by prize with colors per prize rank."""
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        for index, (name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[index] if index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}--- {name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                print(f"{color}  No winners drawn.{reset}")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"{color}  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months{reset}"
                )
            print()

    def _results_plain_lines(self):
        lines = ["=== Draw Results ==="]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for name, winners in self._results.items():
            lines.append(f"--- {name} ({len(winners)} winner(s)) ---")
            if not winners:
                lines.append("  No winners drawn.")
            for position, winner in enumerate(winners, start=1):
                lines.append(
                    f"  {position}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {self._department(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months"
                )
            lines.append("")
        return lines

    # ------------------------------------------------------------------
    # Fairness report
    # ------------------------------------------------------------------
    def _fairness_lines(self, employees):
        lines = ["=" * 60, "Lottery Fairness Report", "=" * 60]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = [w for winners_list in self._results.values() for w in winners_list]
        if not winners:
            lines.append("No winners available for fairness analysis.")
            return lines

        # 1. Z-test on participation points
        all_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(w["score"]) for w in winners]
        overall_mean = _mean(all_scores)
        sigma = _sample_std(all_scores)
        winner_mean = _mean(winner_scores)
        n_winners = len(winner_scores)
        if sigma > 0 and n_winners > 0:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(n_winners))
            z_p = _two_sided_normal_p(z_value)
        else:
            z_value = 0.0
            z_p = 1.0

        lines.append("")
        lines.append("1. Participation points Z-test (winners vs. overall)")
        lines.append(f"   Overall mean points : {overall_mean:.4f}")
        lines.append(f"   Winners mean points : {winner_mean:.4f} (n = {n_winners})")
        lines.append(f"   Z value             : {z_value:.4f}")
        lines.append(f"   p-value             : {z_p:.4f}")
        lines.append(f"   Result              : {_verdict(z_p)}")

        # 2. Chi-square test on department winner ratios
        total_employees = len(employees)
        dept_totals = Counter(self._department(e["employee_id"]) for e in employees)
        dept_wins = Counter(self._department(w["employee_id"]) for w in winners)

        lines.append("")
        lines.append("2. Department winner ratio vs. department proportion (Chi-square test)")
        lines.append(
            f"   {'Dept':<6}{'Headcount%':>12}{'Winner%':>12}{'Observed':>10}{'Expected':>10}"
        )
        chi2 = 0.0
        categories = 0
        for dept in sorted(dept_totals):
            share = dept_totals[dept] / total_employees
            observed = dept_wins.get(dept, 0)
            expected = n_winners * share
            winner_ratio = observed / n_winners
            lines.append(
                f"   {dept:<6}{share * 100:>11.2f}%{winner_ratio * 100:>11.2f}%"
                f"{observed:>10}{expected:>10.2f}"
            )
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                categories += 1

        df = categories - 1
        chi_p = _chi_square_p(chi2, df)
        lines.append(f"   Chi-square value (chi2) : {chi2:.4f}")
        lines.append(f"   Degrees of freedom      : {max(df, 0)}")
        lines.append(f"   p-value                 : {chi_p:.4f}")
        lines.append(f"   Result                  : {_verdict(chi_p)}")

        lines.append("")
        overall_ok = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
        lines.append(
            "Overall conclusion: "
            + ("Statistically consistent with randomness" if overall_ok
               else "Statistically inconsistent with randomness in at least one test")
        )
        lines.append("=" * 60)
        return lines

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        """Return the full TXT report content (results plus fairness report)."""
        parts = self._results_plain_lines() + [""] + self._fairness_lines(employees)
        return "\n".join(parts) + "\n"

    def save_report(self, employees):
        """Save the report to a timestamped TXT file and return its path."""
        content = self.generate_report_content(employees)
        return self._file_utils.save_result_file(content)
