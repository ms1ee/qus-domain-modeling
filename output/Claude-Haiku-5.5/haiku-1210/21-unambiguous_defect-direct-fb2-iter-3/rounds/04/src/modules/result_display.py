"""Result visualization, fairness testing (Z-test and chi-squared test) and report generation."""

import datetime
import math
from collections import Counter

from utils.file_utils import FileUtils


RESET = "\033[0m"
PRIZE_COLORS = ["\033[91m", "\033[94m", "\033[92m"]  # red, blue, green
ALPHA = 0.05


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _sample_stdev(values):
    n = len(values)
    if n < 2:
        return 0.0
    m = _mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))


def _z_two_sided_p(z_value):
    """Two-sided p-value of the standard normal distribution."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def _gammaincc(s, x):
    """Regularized upper incomplete gamma function Q(s, x)."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + s * math.log(x) - math.lgamma(s)
    if x < s + 1.0:
        ap = s
        total = 1.0 / s
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        return 1.0 - total * math.exp(log_prefix)
    tiny = 1e-300
    b = x + 1.0 - s
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - s)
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
    return math.exp(log_prefix) * h


def _chi2_sf(chi2_value, df):
    """Survival function (p-value) of the chi-squared distribution."""
    return _gammaincc(df / 2.0, chi2_value / 2.0)


def _department_of(employee):
    return employee.get("department") or str(employee["employee_id"])[:2]


class ResultDisplay:
    """Displays draw results, fairness reports and saves TXT reports."""

    def __init__(self):
        self.results = {}
        self.file_utils = FileUtils()

    def set_results(self, results):
        self.results = dict(results) if results else {}

    def _all_winners(self):
        return [winner for winners in self.results.values() for winner in winners]

    def display_results(self):
        """Print winners grouped by prize with colors by prize rank."""
        if not self.results:
            print("No draw results available.")
            return
        header = f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':<10}{'Tenure(m)':<10}"
        for position, (prize_name, winners) in enumerate(self.results.items()):
            color = PRIZE_COLORS[position] if position < len(PRIZE_COLORS) else RESET
            print(f"\n{color}=== {prize_name} ({len(winners)} winner(s)) ==={RESET}")
            if not winners:
                print(f"{color}No winners (draw terminated for this prize).{RESET}")
                continue
            print(f"{color}{header}{RESET}")
            for index, winner in enumerate(winners, 1):
                line = (f"{index:<6}{winner['name']:<14}{winner['employee_id']:<14}"
                        f"{_department_of(winner):<8}{winner['score']:<10}{winner['tenure']:<10}")
                print(f"{color}{line}{RESET}")

    def _fairness_lines(self, employees):
        lines = ["Fairness Report", "=" * 70]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        if not winners:
            lines.append("No winners drawn; Z-test and Chi-squared Test skipped.")
            return lines

        population_scores = [emp["score"] for emp in employees]
        population_mean = _mean(population_scores)
        population_sd = _sample_stdev(population_scores)
        winner_scores = [winner["score"] for winner in winners]
        winner_mean = _mean(winner_scores)
        n_winners = len(winners)

        lines.append("Test 1: Z-test (one-sample mean test on participation points)")
        lines.append(f"  Population mean (overall)  : {population_mean:.4f}")
        lines.append(f"  Population std deviation   : {population_sd:.4f}")
        lines.append(f"  Winners mean               : {winner_mean:.4f}  (n = {n_winners})")
        p_points = None
        if population_sd == 0:
            p_points = 1.0 if abs(winner_mean - population_mean) < 1e-12 else 0.0
            lines.append(f"  Z-statistic                : undefined (zero variance); p-value = {p_points:.4f}")
        else:
            z_value = (winner_mean - population_mean) / (population_sd / math.sqrt(n_winners))
            p_points = _z_two_sided_p(z_value)
            lines.append(f"  Z-statistic                : z = {z_value:.4f}")
            lines.append(f"  p-value (two-sided)        : p = {p_points:.4f}")

        lines.append("")
        lines.append("Test 2: Chi-squared Test (department winner ratios vs. department proportions)")
        population_depts = Counter(_department_of(emp) for emp in employees)
        winner_depts = Counter(_department_of(winner) for winner in winners)
        total_employees = len(employees)
        k = len(population_depts)

        lines.append(f"  {'Dept':<8}{'Headcount':<12}{'Pop. ratio':<12}{'Winners':<10}{'Win ratio':<12}{'Expected':<10}")
        chi2 = 0.0
        small_expected = False
        for dept in sorted(population_depts):
            pop_count = population_depts[dept]
            pop_ratio = pop_count / total_employees
            observed = winner_depts.get(dept, 0)
            expected = n_winners * pop_ratio
            if expected < 5:
                small_expected = True
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
            win_ratio = observed / n_winners
            lines.append(f"  {dept:<8}{pop_count:<12}{pop_ratio:<12.4f}{observed:<10}{win_ratio:<12.4f}{expected:<10.2f}")

        p_dept = None
        if k < 2:
            lines.append("  Chi-squared statistic      : skipped (only one department).")
        else:
            df = k - 1
            p_dept = _chi2_sf(chi2, df)
            lines.append(f"  Chi-squared statistic      : chi2 = {chi2:.4f}, df = {df}")
            lines.append(f"  p-value                    : p = {p_dept:.4f}")
            if small_expected:
                lines.append("  Note: some expected counts are below 5; the Chi-squared approximation is rough.")

        lines.append("")
        significant = [p for p in (p_points, p_dept) if p is not None and p < ALPHA]
        available = [p for p in (p_points, p_dept) if p is not None]
        if significant:
            lines.append(f"Verdict: FAIL - Result is NOT reasonable (significant deviation, alpha = {ALPHA}).")
            lines.append("Marked as: unreasonable - manual review recommended.")
        elif not available:
            lines.append("Verdict: INCONCLUSIVE - statistical tests could not be completed.")
            lines.append("Marked as: inconclusive.")
        else:
            lines.append(f"Verdict: PASS - Result is reasonable (no significant deviation, alpha = {ALPHA}).")
            lines.append("Marked as: reasonable.")
        return lines

    def display_fairness_report(self, employees):
        print("\n" + "\n".join(self._fairness_lines(employees)))

    def generate_report_content(self, employees):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "Cheng Qingdao District 1 Lottery Report",
            "=" * 70,
            f"Generated at   : {now}",
            f"Total employees: {len(employees)}",
            f"Total prizes   : {len(self.results)}",
            "",
        ]
        if not self.results:
            lines.append("No draw results available.")
        for prize_name, winners in self.results.items():
            lines.append(f"[{prize_name}] winners: {len(winners)}")
            lines.append(f"{'No.':<6}{'Name':<14}{'Employee ID':<14}{'Dept':<8}{'Points':<10}{'Tenure(m)':<10}")
            if not winners:
                lines.append("No winners (draw terminated for this prize).")
            for index, winner in enumerate(winners, 1):
                lines.append(f"{index:<6}{winner['name']:<14}{winner['employee_id']:<14}"
                             f"{_department_of(winner):<8}{winner['score']:<10}{winner['tenure']:<10}")
            lines.append("")

        lines.extend(self._fairness_lines(employees))
        return "\n".join(lines) + "\n"

    def save_report(self, employees):
        content = self.generate_report_content(employees)
        return self.file_utils.save_text_file("lottery_result", content)
