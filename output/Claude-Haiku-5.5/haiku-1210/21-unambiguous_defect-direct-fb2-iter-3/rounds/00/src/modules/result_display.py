"""Result visualization, fairness testing and report generation."""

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


def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    max_iter = 300
    eps = 3e-14
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betainc(a, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _t_two_sided_p(t_value, df):
    """Two-sided p-value of Student's t distribution."""
    x = df / (df + t_value * t_value)
    return _betainc(df / 2.0, 0.5, x)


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
    """Survival function (p-value) of chi-square distribution."""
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
        lines = ["Fairness Report", "-" * 70]
        if not employees:
            lines.append("No employee data available.")
            return lines

        winners = self._all_winners()
        if not winners:
            lines.append("No winners drawn; fairness tests skipped.")
            return lines

        population_scores = [emp["score"] for emp in employees]
        population_mean = _mean(population_scores)
        winner_scores = [winner["score"] for winner in winners]
        winner_mean = _mean(winner_scores)
        n_winners = len(winners)

        lines.append(f"Test 1: Participation points (winners vs. overall)")
        lines.append(f"  Overall mean points : {population_mean:.2f}")
        lines.append(f"  Winners mean points : {winner_mean:.2f}  (n = {n_winners})")

        p_points = None
        if n_winners < 2:
            lines.append("  One-sample t-test   : skipped (fewer than 2 winners).")
        else:
            sample_sd = _sample_stdev(winner_scores)
            df = n_winners - 1
            if sample_sd == 0:
                t_value = None
                p_points = 1.0 if abs(winner_mean - population_mean) < 1e-12 else 0.0
                lines.append(f"  One-sample t-test   : winners have identical points; p = {p_points:.4f}")
            else:
                t_value = (winner_mean - population_mean) / (sample_sd / math.sqrt(n_winners))
                p_points = _t_two_sided_p(t_value, df)
                lines.append(f"  One-sample t-test   : t = {t_value:.4f}, df = {df}, p = {p_points:.4f}")

        lines.append("")
        lines.append("Test 2: Department winner ratios vs. department proportions")
        population_depts = Counter(_department_of(emp) for emp in employees)
        winner_depts = Counter(_department_of(winner) for winner in winners)
        total_employees = len(employees)
        k = len(population_depts)

        lines.append(f"  {'Dept':<8}{'Population':<14}{'Pop. ratio':<14}{'Winners':<10}{'Win ratio':<12}{'Expected':<10}")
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
            lines.append(f"  {dept:<8}{pop_count:<14}{pop_ratio:<14.4f}{observed:<10}{win_ratio:<12.4f}{expected:<10.2f}")

        p_dept = None
        if k < 2:
            lines.append("  Chi-square test     : skipped (only one department).")
        else:
            df = k - 1
            p_dept = _chi2_sf(chi2, df)
            lines.append(f"  Chi-square test     : chi2 = {chi2:.4f}, df = {df}, p = {p_dept:.4f}")
            if small_expected:
                lines.append("  Note: some expected counts are below 5; the chi-square approximation is rough.")

        lines.append("")
        significant = [p for p in (p_points, p_dept) if p is not None and p < ALPHA]
        available = [p for p in (p_points, p_dept) if p is not None]
        if significant:
            verdict = ("Verdict: DEVIATION DETECTED - at least one test is significant "
                       f"(alpha = {ALPHA}). Manual review is recommended.")
        elif not available:
            verdict = "Verdict: INSUFFICIENT DATA - statistical tests could not be completed."
        else:
            verdict = (f"Verdict: REASONABLE - no statistically significant deviation detected "
                       f"(alpha = {ALPHA}).")
        lines.append(verdict)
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
        return self.file_utils.save_text_file("lottery_report", content)
