"""Result presentation, fairness verification and report export."""

import math
import os
import statistics
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils

SIGNIFICANCE_LEVEL = 0.05
RESET_COLOR = "\033[0m"
# First Prize: red, Second Prize: blue, Third Prize: green, others: default
RANK_COLORS = ("\033[31m", "\033[34m", "\033[32m")
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Statistically inconsistent with randomness"


class ResultDisplay:
    """Displays draw results and generates fairness reports."""

    def __init__(self, file_utils=None):
        self._results = {}
        self._file_utils = file_utils if file_utils is not None else FileUtils()

    def set_results(self, results):
        """Store the draw results (dict of prize name to winner list)."""
        self._results = dict(results) if results else {}

    def display_results(self):
        """Print the draw results grouped by prize with colors."""
        print(self._render_results(colored=True))

    def display_fairness_report(self, employees):
        """Print the fairness report (English)."""
        print(self._render_fairness(employees))

    def generate_report_content(self, employees):
        """Return the plain-text content of the results TXT file."""
        lines = [
            "Cheng Qingdao District 1 Lottery Results",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
            self._render_results(colored=False),
            "",
            self._render_fairness(employees),
        ]
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report to LotteryResults_YYYYMMDD_HHMMSS.txt.

        Returns the absolute path of the saved file.
        """
        filename = self._file_utils.build_result_filename(datetime.now())
        path = os.path.abspath(filename)
        content = self.generate_report_content(employees)
        return self._file_utils.write_text(path, content)

    # ----------------------------------------------------------------- results

    def _render_results(self, colored):
        if not self._results:
            return "No lottery results available."
        lines = ["=== Lottery Results ==="]
        for rank, (prize_name, winners) in enumerate(self._results.items()):
            color = RANK_COLORS[rank] if colored and rank < len(RANK_COLORS) else ""
            reset = RESET_COLOR if color else ""
            lines.append(f"{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                lines.append("  No winners (draw terminated or no candidates).")
                lines.append("")
                continue
            lines.append(
                f"  {'No.':<5}{'Name':<16}{'Employee ID':<14}"
                f"{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
            )
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {index:<5}{emp['name']:<16}{emp['employee_id']:<14}"
                    f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}"
                )
            lines.append("")
        return "\n".join(lines).rstrip("\n")

    # ----------------------------------------------------------------- fairness

    def _render_fairness(self, employees):
        lines = ["=== Fairness Report ==="]
        if not employees:
            lines.append("No employee data available.")
            return "\n".join(lines)

        winners = [w for winner_list in self._results.values() for w in winner_list]
        if not winners:
            lines.append("No winners to evaluate.")
            return "\n".join(lines)

        n = len(employees)
        lines.append(f"Total employees: {n}; total winner entries: {len(winners)}")
        lines.append("")

        # Z-test on participation points: winners vs. overall population.
        population_scores = [float(e["score"]) for e in employees]
        population_mean = statistics.mean(population_scores)
        population_std = statistics.pstdev(population_scores)
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = statistics.mean(winner_scores)
        m = len(winner_scores)
        if population_std == 0:
            z_value = 0.0
        else:
            z_value = (winner_mean - population_mean) / (population_std / math.sqrt(m))
        p_z = math.erfc(abs(z_value) / math.sqrt(2.0))  # two-sided p-value

        lines.append("[1] Z-test: participation points of winners vs. overall mean")
        lines.append(f"    Overall mean points : {population_mean:.2f}")
        lines.append(f"    Winners mean points : {winner_mean:.2f}")
        lines.append(f"    Z = {z_value:.4f}, p-value = {p_z:.4f}")
        lines.append(f"    Result: {self._verdict(p_z)}")
        lines.append("")

        # Chi-square test on department-wise winner ratios.
        dept_total = Counter(e["employee_id"][:2] for e in employees)
        dept_win = Counter(w["employee_id"][:2] for w in winners)
        winner_count = len(winners)
        chi2 = 0.0
        lines.append("[2] Chi-square test: department winner ratios vs. department proportions")
        lines.append(
            f"    {'Dept':<8}{'Headcount':<12}{'Dept %':<10}"
            f"{'Winners':<10}{'Winner %':<10}"
        )
        for dept, count in sorted(dept_total.items()):
            expected = winner_count * count / n
            observed = dept_win.get(dept, 0)
            chi2 += (observed - expected) ** 2 / expected
            lines.append(
                f"    {dept:<8}{count:<12}{count / n * 100:<10.2f}"
                f"{observed:<10}{observed / winner_count * 100:<10.2f}"
            )
        df = len(dept_total) - 1
        p_chi = chi_square_survival(chi2, df)
        lines.append(f"    Chi-square = {chi2:.4f}, df = {df}, p-value = {p_chi:.4f}")
        lines.append(f"    Result: {self._verdict(p_chi)}")
        return "\n".join(lines)

    @staticmethod
    def _verdict(p_value):
        if p_value > SIGNIFICANCE_LEVEL:
            return CONSISTENT_TEXT
        return INCONSISTENT_TEXT


def chi_square_survival(x_value, df):
    """Return P(X >= x_value) for a chi-square distribution with df degrees."""
    if df <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x_value / 2.0)


def regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gamma_series(a, x)
    return _gamma_continued_fraction(a, x)


def _gamma_series(a, x, max_iter=1000, eps=1e-12):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    term = 1.0 / a
    total = term
    ap = a
    for _ in range(max_iter):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * eps:
            break
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return total * math.exp(log_prefactor)


def _gamma_continued_fraction(a, x, max_iter=1000, eps=1e-12, tiny=1e-300):
    """Regularized upper incomplete gamma Q(a, x) via Lentz's continued fraction."""
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, max_iter + 1):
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
        if abs(delta - 1.0) < eps:
            break
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    return math.exp(log_prefactor) * h
