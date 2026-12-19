"""Result presentation, fairness report, and report export."""

import math
import os
from collections import Counter
from datetime import datetime

from modules.employee_manager import (
    format_employee_header,
    format_employee_row,
    get_department,
)
from utils.file_utils import FileUtils

RESET_COLOR = "\033[0m"
PRIZE_COLORS = (
    "\033[31m",  # First prize: red
    "\033[34m",  # Second prize: blue
    "\033[32m",  # Third prize: green
)
SIGNIFICANCE_LEVEL = 0.05


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_gamma = math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(-x + a * math.log(x) - log_gamma)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (modified Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return max(0.0, min(1.0, math.exp(-x + a * math.log(x) - log_gamma) * h))


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-squared distribution."""
    if df <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, statistic / 2.0)


def randomness_grade(min_p_value):
    """Automatic letter grade for randomness based on the smallest p-value."""
    if min_p_value >= 0.10:
        return "A"
    if min_p_value >= SIGNIFICANCE_LEVEL:
        return "B"
    return "C"


def randomness_score(min_p_value):
    """Automatic 0-100 randomness score: 100 * min(1, min_p / 0.5)."""
    return round(100.0 * min(1.0, max(0.0, min_p_value) / 0.5), 1)


class ResultDisplay:
    """Displays draw results and fairness reports, and exports them to TXT."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = {name: list(winners) for name, winners in results.items()}

    def has_results(self):
        return bool(self.results)

    def display_results(self, use_color=True):
        """Print winners grouped by prize, colored by prize position."""
        if not self.results:
            print("No draw results available.")
            return

        for index, (name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[index] if use_color and index < len(PRIZE_COLORS) else ""
            reset = RESET_COLOR if color else ""
            print(f"{color}=== {name} ({len(winners)} winner(s)) ==={reset}")
            if not winners:
                print(f"{color}  (no winners){reset}")
            else:
                print(f"{color}{format_employee_header()}{reset}")
                for i, emp in enumerate(winners, start=1):
                    print(f"{color}{format_employee_row(i, emp)}{reset}")
            print()

    def evaluate_fairness(self, employees):
        """Compute fairness statistics and an automatic randomness verdict.

        Returns a dict with keys: winner_count, population_mean, winner_mean,
        z_statistic, z_p_value, chi2_statistic, chi2_df, chi2_p_value,
        verdict ("PASS"/"FAIL"), grade ("A"/"B"/"C"), score (0-100).
        Returns None when there is nothing to evaluate.
        """
        if not employees:
            return None
        winners = self._unique_winners()
        if not winners:
            return None

        # Z-test: mean participation points of winners vs overall mean.
        scores = [float(e["score"]) for e in employees]
        population_mean = sum(scores) / len(scores)
        population_std = math.sqrt(
            sum((s - population_mean) ** 2 for s in scores) / len(scores)
        )
        winner_scores = [float(w["score"]) for w in winners]
        n = len(winner_scores)
        winner_mean = sum(winner_scores) / n
        if population_std == 0:
            z_stat = 0.0
        else:
            z_stat = (winner_mean - population_mean) / (population_std / math.sqrt(n))
        z_p = math.erfc(abs(z_stat) / math.sqrt(2))  # two-sided

        # Chi-squared goodness-of-fit: winners per department vs department proportion.
        population_depts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_depts = Counter(get_department(w["employee_id"]) for w in winners)
        chi2_stat = 0.0
        for dept, count in population_depts.items():
            expected = n * count / len(employees)
            observed = winner_depts.get(dept, 0)
            if expected > 0:
                chi2_stat += (observed - expected) ** 2 / expected
        chi2_df = len(population_depts) - 1
        chi2_p = chi_square_sf(chi2_stat, chi2_df)

        min_p = min(z_p, chi2_p)
        verdict = (
            "PASS"
            if z_p >= SIGNIFICANCE_LEVEL and chi2_p >= SIGNIFICANCE_LEVEL
            else "FAIL"
        )
        return {
            "winner_count": n,
            "population_mean": population_mean,
            "winner_mean": winner_mean,
            "z_statistic": z_stat,
            "z_p_value": z_p,
            "chi2_statistic": chi2_stat,
            "chi2_df": chi2_df,
            "chi2_p_value": chi2_p,
            "verdict": verdict,
            "grade": randomness_grade(min_p),
            "score": randomness_score(min_p),
        }

    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        for line in self._fairness_lines(employees):
            print(line)

    def generate_report_content(self, employees):
        """Return the full TXT report content (results and fairness report)."""
        lines = [
            "CHENG QINGDAO DISTRICT 1 LOTTERY REPORT",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            "DRAW RESULTS",
            "-" * 60,
        ]
        if not self.results:
            lines.append("No draw results available.")
        for name, winners in self.results.items():
            lines.append(f"[{name}] {len(winners)} winner(s)")
            if not winners:
                lines.append("  (no winners)")
            else:
                lines.append("  " + format_employee_header())
                for i, emp in enumerate(winners, start=1):
                    lines.append("  " + format_employee_row(i, emp))
            lines.append("")

        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save draw results and the fairness report as a TXT file in the current
        working directory and return its path.

        File name format: lottery_result_YYYYMMDD_HHMMSS.txt
        """
        content = self.generate_report_content(employees)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(os.getcwd(), f"lottery_result_{stamp}.txt")
        return self.file_utils.write_text(path, content)

    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self.results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees):
        lines = ["=" * 60, "FAIRNESS REPORT", "=" * 60]

        if not employees:
            lines.append("No employee data available.")
            return lines

        stats = self.evaluate_fairness(employees)
        if stats is None:
            lines.append("No winners to evaluate.")
            return lines

        n = stats["winner_count"]

        lines.append("1. Participation points: winners vs. overall mean (Z-test)")
        lines.append(
            f"   Overall mean points : {stats['population_mean']:.2f} (N={len(employees)})"
        )
        lines.append(f"   Winners mean points : {stats['winner_mean']:.2f} (n={n})")
        lines.append(f"   Z statistic         : {stats['z_statistic']:.4f}")
        lines.append(f"   Two-sided p-value   : {stats['z_p_value']:.4f}")
        lines.append("")

        population_depts = Counter(get_department(e["employee_id"]) for e in employees)
        winner_depts = Counter(get_department(w["employee_id"]) for w in self._unique_winners())

        lines.append("2. Department winner ratio vs. department proportion")
        lines.append(f"   {'Dept':<6} {'Headcount%':>12} {'Winners%':>10} {'Diff(pp)':>10}")
        for dept in sorted(population_depts):
            pop_pct = population_depts[dept] / len(employees) * 100
            win_pct = winner_depts.get(dept, 0) / n * 100
            lines.append(
                f"   {dept:<6} {pop_pct:>11.2f}% {win_pct:>9.2f}% {win_pct - pop_pct:>+10.2f}"
            )
        lines.append("")
        lines.append(
            f"   Chi-squared statistic : {stats['chi2_statistic']:.4f} "
            f"(df={stats['chi2_df']})"
        )
        lines.append(f"   Chi-squared p-value   : {stats['chi2_p_value']:.4f}")
        lines.append("")
        lines.append(f"Randomness verdict (alpha={SIGNIFICANCE_LEVEL}): {stats['verdict']}")
        lines.append(f"Randomness grade: {stats['grade']}")
        lines.append(f"Randomness score: {stats['score']:.1f}/100")
        lines.append("=" * 60)
        return lines
