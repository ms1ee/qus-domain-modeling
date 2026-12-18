"""Result presentation, fairness analysis and TXT report generation."""

import datetime
import math
from collections import Counter

from modules.employee_manager import department_of
from utils.file_utils import FileUtils

RESET = "\033[0m"
RANK_COLORS = ["\033[31m", "\033[34m", "\033[32m"]  # First: red, Second: blue, Third: green
ALPHA = 0.05


def _gamma_upper_regularized(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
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
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefix)
        return max(0.0, 1.0 - p)
    # Continued fraction (modified Lentz) for Q(a, x)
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
    return min(1.0, math.exp(log_prefix) * h)


def chi_square_sf(x, df):
    """Survival function (p-value) of the chi-square distribution."""
    return _gamma_upper_regularized(df / 2.0, x / 2.0)


def _conclusion(p):
    if p > ALPHA:
        return "Statistically consistent with randomness"
    return "Statistically inconsistent with randomness (p <= 0.05)"


class ResultDisplay:
    """Displays draw results, fairness reports, and saves TXT reports."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        """Store draw results (prize name -> list of winners), preserving prize order."""
        self.results = {name: list(winners) for name, winners in results.items()}

    def display_results(self):
        """Print results grouped by prize with per-prize colors."""
        for line in self._result_lines(colored=True):
            print(line)

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report content (results and fairness report)."""
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {now}",
            f"Employees in candidate list: {len(employees)}",
            "",
        ]
        lines.extend(self._result_lines(colored=False))
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt and return its path."""
        content = self.generate_report_content(employees)
        return self.file_utils.save_text_report(content, directory=".")

    def _all_winners(self):
        return [winner for winners in self.results.values() for winner in winners]

    def _result_lines(self, colored=False):
        lines = ["=== Lottery Results ==="]
        if not self.results:
            lines.append("No draw results available.")
            return lines
        for rank, (prize, winners) in enumerate(self.results.items()):
            color = RANK_COLORS[rank] if colored and rank < len(RANK_COLORS) else ""
            reset = RESET if color else ""
            lines.append(f"{color}--- {prize} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append(f"{color}  (no winners){reset}")
            for idx, winner in enumerate(winners, start=1):
                lines.append(
                    f"{color}  {idx:>3}. {winner['name']} | ID: {winner['employee_id']} | "
                    f"Dept: {department_of(winner['employee_id'])} | "
                    f"Points: {winner['score']} | Tenure: {winner['tenure']} months{reset}"
                )
        return lines

    def _fairness_lines(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return lines
        winners = self._all_winners()
        if not winners:
            lines.append("No winners to analyze.")
            return lines

        z_lines, z_p = self._z_test(employees, winners)
        chi_lines, chi_p = self._chi_square_test(employees, winners)
        lines.extend(z_lines)
        lines.append("")
        lines.extend(chi_lines)
        lines.append("")
        overall = z_p > ALPHA and chi_p > ALPHA
        lines.append(f"Overall conclusion: {_conclusion(min(z_p, chi_p))}" if overall
                     else f"Overall conclusion: {_conclusion(min(z_p, chi_p))}")
        return lines

    def _z_test(self, employees, winners):
        scores = [float(e["score"]) for e in employees]
        n = len(winners)
        mu = sum(scores) / len(scores)
        sigma = math.sqrt(sum((x - mu) ** 2 for x in scores) / len(scores))
        winner_mean = sum(float(w["score"]) for w in winners) / n

        lines = [
            "1) Participation points Z-test (winners vs. overall)",
            f"   Overall mean: {mu:.4f} | Winners mean: {winner_mean:.4f} | Winner count: {n}",
        ]
        if sigma == 0:
            z = 0.0
            p = 1.0
        else:
            z = (winner_mean - mu) / (sigma / math.sqrt(n))
            p = math.erfc(abs(z) / math.sqrt(2.0))
        lines.append(f"   z = {z:.4f}, p-value = {p:.4f}")
        lines.append(f"   Conclusion: {_conclusion(p)}")
        return lines, p

    def _chi_square_test(self, employees, winners):
        total_counts = Counter(department_of(e["employee_id"]) for e in employees)
        win_counts = Counter(department_of(w["employee_id"]) for w in winners)
        population = len(employees)
        n = len(winners)

        lines = ["2) Department winner ratio Chi-square test"]
        chi2 = 0.0
        k = 0
        for dept in sorted(total_counts):
            proportion = total_counts[dept] / population
            expected = n * proportion
            observed = win_counts.get(dept, 0)
            winner_ratio = observed / n
            lines.append(
                f"   Dept {dept}: proportion {proportion * 100:.2f}% | "
                f"winner ratio {winner_ratio * 100:.2f}% | observed {observed} | expected {expected:.2f}"
            )
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                k += 1

        df = k - 1
        if df < 1:
            p = 1.0
            lines.append("   Not enough departments for a chi-square test; treated as consistent.")
        else:
            p = chi_square_sf(chi2, df)
        lines.append(f"   χ² = {chi2:.4f}, df = {df}, p-value = {p:.4f}")
        lines.append(f"   Conclusion: {_conclusion(p)}")
        return lines, p
