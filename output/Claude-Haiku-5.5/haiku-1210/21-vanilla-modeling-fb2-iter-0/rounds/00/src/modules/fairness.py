"""Fairness statistics: Z-test on participation points and chi-square on departments."""

import math
from dataclasses import dataclass, field
from datetime import datetime
from statistics import mean, pstdev

SIGNIFICANCE_LEVEL = 0.05


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    proportion: float
    winners: int
    expected: float


@dataclass
class FairnessReport:
    generated_at: datetime
    winner_count: int
    winner_mean_points: object
    overall_mean_points: object
    z_statistic: object
    z_p_value: object
    chi2_statistic: object
    chi2_df: int
    chi2_p_value: object
    departments: list = field(default_factory=list)
    is_consistent_with_randomness: bool = False


def normal_two_sided_p(z_value):
    """Two-sided p-value for a standard normal statistic: 2 * (1 - Phi(|z|))."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def _regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if x <= 0:
        return 1.0
    eps = 1e-12
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series for P(a, x), then Q = 1 - P.
        ap = a
        delta = 1.0 / a
        total = delta
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))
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
        if abs(delta - 1.0) < eps:
            break
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def chi_square_sf(statistic, df):
    """Survival function (p-value) of the chi-square distribution."""
    return _regularized_gamma_q(df / 2.0, statistic / 2.0)


class FairnessAnalyzer:
    """Computes the fairness report for a set of draw results."""

    def analyze(self, employees, results):
        now = datetime.now()
        winners = [winner for group in results.values() for winner in group]
        total = len(employees)
        overall_mean = mean(emp["score"] for emp in employees) if total else None

        dept_headcount = {}
        for emp in employees:
            code = emp["employee_id"][:2]
            dept_headcount[code] = dept_headcount.get(code, 0) + 1

        if total == 0 or not winners:
            return FairnessReport(
                generated_at=now,
                winner_count=len(winners),
                winner_mean_points=None,
                overall_mean_points=overall_mean,
                z_statistic=None,
                z_p_value=None,
                chi2_statistic=None,
                chi2_df=0,
                chi2_p_value=None,
                departments=[],
                is_consistent_with_randomness=False,
            )

        n = len(winners)
        winner_mean = mean(w["score"] for w in winners)
        overall_scores = [emp["score"] for emp in employees]
        sigma = pstdev(overall_scores)
        if sigma == 0:
            z_value = 0.0
        else:
            z_value = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
        z_p = normal_two_sided_p(z_value)

        winner_dept = {code: 0 for code in dept_headcount}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_dept[code] = winner_dept.get(code, 0) + 1

        departments = []
        chi2 = 0.0
        for code in sorted(dept_headcount):
            headcount = dept_headcount[code]
            proportion = headcount / total
            expected = n * proportion
            observed = winner_dept[code]
            chi2 += (observed - expected) ** 2 / expected
            departments.append(
                DepartmentRow(
                    code=code,
                    headcount=headcount,
                    proportion=proportion,
                    winners=observed,
                    expected=expected,
                )
            )

        df = len(dept_headcount) - 1
        if df > 0:
            chi2_p = chi_square_sf(chi2, df)
        else:
            chi2 = 0.0
            chi2_p = 1.0

        consistent = z_p > SIGNIFICANCE_LEVEL and chi2_p > SIGNIFICANCE_LEVEL
        return FairnessReport(
            generated_at=now,
            winner_count=n,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            z_statistic=z_value,
            z_p_value=z_p,
            chi2_statistic=chi2,
            chi2_df=df,
            chi2_p_value=chi2_p,
            departments=departments,
            is_consistent_with_randomness=consistent,
        )
