"""Result presentation, fairness verification and report generation."""

import math
from collections import Counter
from datetime import datetime

from utils.file_utils import FileUtils


ANSI_RESET = "\033[0m"
# Colours by prize position: first red, second blue, third green, others default.
PRIZE_COLORS = ("\033[31m", "\033[34m", "\033[32m")
REPORT_PREFIX = "LotteryResults"
SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_MARK = "Statistically consistent with randomness"
INCONSISTENT_MARK = "Not statistically consistent with randomness"


def randomness_mark(p_value):
    """Automatic marking: p > 0.05 is consistent with randomness."""
    if p_value > SIGNIFICANCE_LEVEL:
        return CONSISTENT_MARK
    return INCONSISTENT_MARK


def _regularized_gamma_q(a, x):
    """Upper regularized incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x); Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(500):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        p = total * math.exp(log_prefactor)
        return max(0.0, min(1.0, 1.0 - p))
    # Continued fraction (Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b if b != 0 else 1.0 / tiny
    h = d
    for i in range(1, 500):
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
    q = math.exp(log_prefactor) * h
    return max(0.0, min(1.0, q))


def _chi_square_survival(statistic, degrees_of_freedom):
    """P-value of a chi-squared statistic (upper tail)."""
    return _regularized_gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)


class ResultDisplay:
    """Displays draw results and produces the fairness report."""

    def __init__(self):
        self._results = {}
        self._file_utils = FileUtils()

    def set_results(self, results):
        """Store results as returned by LotteryEngine.execute_lottery."""
        self._results = {name: list(winners) for name, winners in results.items()}

    # ------------------------------------------------------------------
    # Results
    # ------------------------------------------------------------------
    @staticmethod
    def _department(employee):
        return employee["employee_id"][:2]

    def display_results(self):
        """Print winners grouped by prize with colour coding."""
        if not self._results:
            print("No draw results available.")
            return
        print("\n=== Draw Results ===")
        header = f"{'No.':>4} | {'Name':<12} | {'Employee ID':<12} | {'Dept':<4} | {'Points':>6} | {'Tenure(m)':>9}"
        for position, (prize_name, winners) in enumerate(self._results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else ""
            reset = ANSI_RESET if color else ""
            print(f"\n{color}--- {prize_name} ({len(winners)} winner(s)) ---{reset}")
            if not winners:
                print(f"{color}  No winners.{reset}")
                continue
            print(f"{color}{header}{reset}")
            for index, emp in enumerate(winners, start=1):
                print(
                    f"{color}{index:>4} | {emp['name']:<12} | {emp['employee_id']:<12} | "
                    f"{self._department(emp):<4} | {emp['score']:>6} | {emp['tenure']:>9}{reset}"
                )
        print()

    def _results_lines(self):
        lines = ["DRAW RESULTS", "-" * 60]
        if not self._results:
            lines.append("No draw results available.")
            return lines
        for prize_name, winners in self._results.items():
            lines.append(f"{prize_name} ({len(winners)} winner(s)):")
            if not winners:
                lines.append("  No winners.")
            for index, emp in enumerate(winners, start=1):
                lines.append(
                    f"  {index}. {emp['name']} | ID: {emp['employee_id']} | "
                    f"Dept: {self._department(emp)} | Points: {emp['score']} | "
                    f"Tenure: {emp['tenure']} months"
                )
            lines.append("")
        return lines

    # ------------------------------------------------------------------
    # Fairness
    # ------------------------------------------------------------------
    def _unique_winners(self):
        seen = set()
        unique = []
        for winners in self._results.values():
            for emp in winners:
                if emp["employee_id"] not in seen:
                    seen.add(emp["employee_id"])
                    unique.append(emp)
        return unique

    def _fairness_lines(self, employees):
        lines = ["FAIRNESS REPORT", "-" * 60]
        total = len(employees)
        if total == 0:
            lines.append("No employee data available.")
            return lines
        winners = self._unique_winners()
        lines.append(f"Total employees: {total}")
        lines.append(f"Unique winners: {len(winners)}")
        lines.append("")

        z_lines, z_p = self._z_test_lines(employees, winners)
        lines.extend(z_lines)
        lines.append("")
        lines.extend(self._department_lines(employees, winners))
        lines.append("")
        chi_lines, chi_p = self._chi_square_lines(employees, winners)
        lines.extend(chi_lines)
        lines.append("")
        lines.extend(self._overall_lines(z_p, chi_p))
        return lines

    def _z_test_lines(self, employees, winners):
        """Return (lines, p_value); p_value is None if the test is not computable."""
        lines = ["Participation points: winners vs. overall (one-sample Z-test)"]
        scores = [emp["score"] for emp in employees]
        n_total = len(scores)
        mean_all = sum(scores) / n_total
        sigma = math.sqrt(sum((s - mean_all) ** 2 for s in scores) / n_total)
        n = len(winners)

        if n == 0:
            lines.append("  Not available: no winners.")
            return lines, None
        if sigma == 0:
            lines.append("  Not available: all employees have identical participation points.")
            return lines, None

        mean_winners = sum(emp["score"] for emp in winners) / n
        z = (mean_winners - mean_all) / (sigma / math.sqrt(n))
        p_value = math.erfc(abs(z) / math.sqrt(2.0))  # two-sided

        lines.append(f"  Overall mean points: {mean_all:.2f}")
        lines.append(f"  Winners mean points: {mean_winners:.2f}")
        lines.append(f"  Z statistic: {z:.4f}")
        lines.append(f"  Two-sided p-value: {p_value:.4f}")
        lines.append(f"  Marking: {randomness_mark(p_value)}")
        return lines, p_value

    def _department_lines(self, employees, winners):
        total = len(employees)
        n = len(winners)
        population = Counter(self._department(emp) for emp in employees)
        won = Counter(self._department(emp) for emp in winners)

        lines = ["Department representation: winners vs. department proportion"]
        lines.append(
            f"  {'Dept':<6}{'Headcount':>10}{'Pop %':>10}{'Winners':>10}{'Win %':>10}{'Diff(pp)':>10}"
        )
        for dept in sorted(population):
            pop_count = population[dept]
            pop_pct = pop_count / total * 100.0
            win_count = won.get(dept, 0)
            win_pct = (win_count / n * 100.0) if n else 0.0
            diff = win_pct - pop_pct
            lines.append(
                f"  {dept:<6}{pop_count:>10}{pop_pct:>9.2f}%{win_count:>10}{win_pct:>9.2f}%{diff:>+10.2f}"
            )
        return lines

    def _chi_square_lines(self, employees, winners):
        """Return (lines, p_value); p_value is None if the test is not computable."""
        lines = ["Department representation: chi-squared goodness-of-fit test"]
        total = len(employees)
        n = len(winners)
        population = Counter(self._department(emp) for emp in employees)
        won = Counter(self._department(emp) for emp in winners)

        if n == 0:
            lines.append("  Not available: no winners.")
            return lines, None
        if len(population) < 2:
            lines.append("  Not available: only one department present.")
            return lines, None

        chi_sq = 0.0
        for dept, pop_count in population.items():
            expected = n * pop_count / total
            observed = won.get(dept, 0)
            chi_sq += (observed - expected) ** 2 / expected

        degrees = len(population) - 1
        p_value = _chi_square_survival(chi_sq, degrees)

        lines.append(f"  Chi-squared (χ²) statistic: {chi_sq:.4f}")
        lines.append(f"  Degrees of freedom: {degrees}")
        lines.append(f"  p-value: {p_value:.4f}")
        lines.append(f"  Marking: {randomness_mark(p_value)}")
        return lines, p_value

    def _overall_lines(self, z_p, chi_p):
        lines = ["Overall fairness verdict:"]
        p_values = [p for p in (z_p, chi_p) if p is not None]
        if not p_values:
            lines.append("  Not available: no tests could be computed.")
        elif all(p > SIGNIFICANCE_LEVEL for p in p_values):
            lines.append(f"  {CONSISTENT_MARK}.")
        else:
            lines.append(f"  {INCONSISTENT_MARK} (at least one test has p <= 0.05).")
        return lines

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def display_fairness_report(self, employees):
        """Print the fairness report in English."""
        print()
        print("\n".join(self._fairness_lines(employees)))
        print()

    def generate_report_content(self, employees):
        """Return the full text of the TXT report (results and fairness)."""
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
            "",
        ]
        lines.extend(self._results_lines())
        lines.append("")
        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        """Save the report as LotteryResults_YYYYMMDD_HHMMSS.txt under output/ and return its path."""
        content = self.generate_report_content(employees)
        path = self._file_utils.build_timestamped_path("output", REPORT_PREFIX, "txt")
        return self._file_utils.write_text(path, content)
