"""Fairness analysis of lottery results using standard statistical tests.

Tests implemented with the standard library only:
  * One-sample t-test: mean participation points of winners vs. overall mean.
  * Chi-square goodness-of-fit test: department winner counts vs. department
    headcount proportions.
"""

import datetime
import math
from dataclasses import dataclass, field

SIGNIFICANCE_LEVEL = 0.05


@dataclass
class DepartmentFairness:
    code: str
    headcount: int
    headcount_ratio: float
    winner_count: int
    winner_ratio: float


@dataclass
class FairnessReport:
    generated_at: datetime.datetime
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    points_test_statistic: float
    points_p_value: float
    department_test_statistic: float
    department_p_value: float
    is_reasonable: bool
    departments: list = field(default_factory=list)


# ---------------------------------------------------------------------- #
# Special functions (numerically stable approximations)
# ---------------------------------------------------------------------- #
def _betacf(a, b, x):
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


def _regularized_incomplete_beta(a, b, x):
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gamma_p_series(a, x):
    ap = a
    total = 1.0 / a
    delta = total
    for _ in range(1000):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_q_continued_fraction(a, x):
    fpmin = 1e-300
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def _regularized_gamma_q(a, x):
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        return max(0.0, 1.0 - _gamma_p_series(a, x))
    return min(1.0, max(0.0, _gamma_q_continued_fraction(a, x)))


def student_t_two_sided_p(t_value, df):
    """Two-sided p-value of Student's t distribution."""
    if df <= 0:
        return 1.0
    x = df / (df + t_value * t_value)
    p = _regularized_incomplete_beta(df / 2.0, 0.5, x)
    return min(1.0, max(0.0, p))


def chi_square_survival(statistic, df):
    """Upper-tail p-value of the chi-square distribution."""
    if df <= 0:
        return 1.0
    return _regularized_gamma_q(df / 2.0, statistic / 2.0)


# ---------------------------------------------------------------------- #
# Analyzer
# ---------------------------------------------------------------------- #
class FairnessAnalyzer:
    """Computes the fairness report for a set of draw results."""

    def __init__(self, employees, results):
        self.employees = list(employees)
        self.results = results

    def unique_winners(self):
        seen = set()
        winners = []
        for prize_winners in self.results.values():
            for winner in prize_winners:
                if winner["employee_id"] not in seen:
                    seen.add(winner["employee_id"])
                    winners.append(winner)
        return winners

    @staticmethod
    def _department_of(employee):
        return employee["employee_id"][:2]

    def analyze(self):
        generated_at = datetime.datetime.now()
        winners = self.unique_winners()
        winner_count = len(winners)

        # Overall mean participation points
        total_people = len(self.employees)
        if total_people:
            overall_mean = sum(e["score"] for e in self.employees) / total_people
        else:
            overall_mean = 0.0

        # Participation points t-test (one-sample, winners vs. overall mean)
        winner_points = [w["score"] for w in winners]
        if winner_count:
            winner_mean = sum(winner_points) / winner_count
        else:
            winner_mean = 0.0

        if winner_count < 2:
            points_t, points_p = 0.0, 1.0
        else:
            variance = sum((x - winner_mean) ** 2 for x in winner_points) / (winner_count - 1)
            std = math.sqrt(variance)
            if std == 0.0:
                points_t = 0.0
                points_p = 1.0 if math.isclose(winner_mean, overall_mean) else 0.0
            else:
                points_t = (winner_mean - overall_mean) / (std / math.sqrt(winner_count))
                points_p = student_t_two_sided_p(points_t, winner_count - 1)

        # Department chi-square goodness-of-fit test
        headcounts = {}
        for employee in self.employees:
            code = self._department_of(employee)
            headcounts[code] = headcounts.get(code, 0) + 1
        winner_counts = {code: 0 for code in headcounts}
        for winner in winners:
            code = self._department_of(winner)
            winner_counts[code] = winner_counts.get(code, 0) + 1

        departments = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            ratio = headcount / total_people if total_people else 0.0
            w_count = winner_counts.get(code, 0)
            w_ratio = w_count / winner_count if winner_count else 0.0
            departments.append(DepartmentFairness(code, headcount, ratio, w_count, w_ratio))

        if winner_count == 0 or len(departments) < 2:
            dept_chi, dept_p = 0.0, 1.0
        else:
            dept_chi = 0.0
            for dept in departments:
                expected = winner_count * dept.headcount_ratio
                if expected > 0:
                    dept_chi += (dept.winner_count - expected) ** 2 / expected
            dept_p = chi_square_survival(dept_chi, len(departments) - 1)

        is_reasonable = (
            winner_count > 0
            and points_p >= SIGNIFICANCE_LEVEL
            and dept_p >= SIGNIFICANCE_LEVEL
        )

        return FairnessReport(
            generated_at=generated_at,
            winner_count=winner_count,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            points_test_statistic=points_t,
            points_p_value=points_p,
            department_test_statistic=dept_chi,
            department_p_value=dept_p,
            is_reasonable=is_reasonable,
            departments=departments,
        )


def format_fairness_report(report):
    """Render a FairnessReport as English text."""
    lines = []
    lines.append("=== Fairness Report ===")
    lines.append(f"Generated at: {report.generated_at.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Number of unique winners: {report.winner_count}")
    lines.append(f"Significance level (alpha): {SIGNIFICANCE_LEVEL}")
    lines.append("")

    if report.winner_count == 0:
        lines.append("No winners to evaluate.")
        lines.append("Conclusion: NOT REASONABLE (no winners were drawn).")
        return "\n".join(lines)

    lines.append("1. Participation points test")
    lines.append("   Method: one-sample t-test (H0: winners' mean points equal the overall mean)")
    lines.append(f"   Overall mean points: {report.overall_mean_points:.4f}")
    lines.append(f"   Winners' mean points: {report.winner_mean_points:.4f}")
    lines.append(f"   t-statistic: {report.points_test_statistic:.4f}")
    lines.append(f"   p-value: {report.points_p_value:.4f}")
    if report.points_p_value >= SIGNIFICANCE_LEVEL:
        lines.append("   Result: no significant difference from the overall mean.")
    else:
        lines.append("   Result: significant difference from the overall mean.")
    lines.append("")

    lines.append("2. Department winner ratio test")
    lines.append(
        "   Method: chi-square goodness-of-fit test "
        "(H0: winners are distributed according to department headcount proportions)"
    )
    lines.append(f"   {'Dept':<8}{'Headcount':>10}{'Dept %':>10}{'Winners':>10}{'Winner %':>10}")
    for dept in report.departments:
        lines.append(
            f"   {dept.code:<8}{dept.headcount:>10}{dept.headcount_ratio * 100:>9.2f}%"
            f"{dept.winner_count:>10}{dept.winner_ratio * 100:>9.2f}%"
        )
    lines.append(f"   Chi-square statistic: {report.department_test_statistic:.4f}")
    lines.append(f"   p-value: {report.department_p_value:.4f}")
    if report.department_p_value >= SIGNIFICANCE_LEVEL:
        lines.append("   Result: winner distribution is consistent with department proportions.")
    else:
        lines.append("   Result: winner distribution deviates from department proportions.")
    lines.append("")

    if report.is_reasonable:
        lines.append("Conclusion: REASONABLE (both tests pass the significance threshold).")
    else:
        lines.append("Conclusion: NOT REASONABLE (at least one test flags a significant deviation).")
    return "\n".join(lines)
