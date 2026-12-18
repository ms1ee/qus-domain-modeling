"""Fairness analysis: mean-points z-test and department chi-square goodness-of-fit test."""

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from modules.models import StatisticalTest

SIGNIFICANCE_LEVEL = 0.05
MIN_EXPECTED_COUNT = 5


@dataclass
class DepartmentComparison:
    code: str
    headcount: int
    expected_share: float
    winners: int
    actual_share: float


@dataclass
class FairnessResult:
    generated_at: datetime
    winner_count: int
    winner_mean_points: Optional[float]
    overall_mean_points: Optional[float]
    tests: List[StatisticalTest] = field(default_factory=list)
    department_rows: List[DepartmentComparison] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    is_reasonable: Optional[bool] = None


def normal_two_sided_p_value(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2.0))


def regularized_gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x <= 0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P.
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        p_value = total * math.exp(log_prefix)
        return min(1.0, max(0.0, 1.0 - p_value))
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
        if abs(delta - 1.0) < 1e-15:
            break
    return min(1.0, max(0.0, math.exp(log_prefix) * h))


def chi_square_survival(statistic, df):
    """P(X >= statistic) for chi-square distribution with df degrees of freedom."""
    if df <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, statistic / 2.0)


class FairnessAnalyzer:
    """Computes fairness statistics for a set of draw results."""

    def analyze(self, employees, results):
        """
        employees: full list of employee dicts (keys: employee_id, score, tenure, name).
        results: dict prize name -> list of winner dicts.
        """
        generated_at = datetime.now()
        winners = [winner for group in results.values() for winner in group]
        if not winners or not employees:
            return FairnessResult(
                generated_at=generated_at,
                winner_count=len(winners),
                winner_mean_points=None,
                overall_mean_points=None,
                notes=["No winners were drawn, so no fairness test could be performed."],
                is_reasonable=None,
            )

        notes = []
        scores_all = [float(employee["score"]) for employee in employees]
        scores_won = [float(winner["score"]) for winner in winners]
        overall_mean = sum(scores_all) / len(scores_all)
        winner_mean = sum(scores_won) / len(scores_won)
        n = len(scores_won)

        # Test 1: one-sample z-test of winners' mean points against the overall mean.
        population_sd = math.sqrt(
            sum((value - overall_mean) ** 2 for value in scores_all) / len(scores_all)
        )
        if population_sd == 0:
            z_stat = 0.0
            p_points = 1.0
            notes.append("All employees have identical points; the points test is not informative.")
        else:
            z_stat = (winner_mean - overall_mean) / (population_sd / math.sqrt(n))
            p_points = normal_two_sided_p_value(z_stat)
        if n < 30:
            notes.append(
                f"Only {n} winner entr{'y' if n == 1 else 'ies'}: the normal approximation of the points test is rough."
            )
        tests = [
            StatisticalTest(
                "One-sample z-test: winners' mean points vs overall mean",
                z_stat,
                p_points,
                p_points < SIGNIFICANCE_LEVEL,
            )
        ]

        # Test 2: chi-square goodness-of-fit of winners by department vs headcount share.
        total_employees = len(employees)
        headcount = Counter(employee["employee_id"][:2] for employee in employees)
        won = Counter(winner["employee_id"][:2] for winner in winners)
        rows = []
        chi_stat = 0.0
        small_expected = False
        for code in sorted(headcount):
            expected_share = headcount[code] / total_employees
            expected = n * expected_share
            observed = won.get(code, 0)
            chi_stat += (observed - expected) ** 2 / expected
            if expected < MIN_EXPECTED_COUNT:
                small_expected = True
            rows.append(
                DepartmentComparison(
                    code=code,
                    headcount=headcount[code],
                    expected_share=expected_share,
                    winners=observed,
                    actual_share=observed / n,
                )
            )
        df = len(headcount) - 1
        if df >= 1:
            p_dept = chi_square_survival(chi_stat, df)
        else:
            chi_stat = 0.0
            p_dept = 1.0
            notes.append("Only one department is present; the department test is not informative.")
        if small_expected:
            notes.append(
                "Some departments have expected winner counts below 5; the chi-square approximation is rough."
            )
        tests.append(
            StatisticalTest(
                "Chi-square goodness-of-fit: winners by department vs headcount share",
                chi_stat,
                p_dept,
                p_dept < SIGNIFICANCE_LEVEL,
            )
        )

        is_reasonable = not any(test.significant for test in tests)
        return FairnessResult(
            generated_at=generated_at,
            winner_count=n,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            tests=tests,
            department_rows=rows,
            notes=notes,
            is_reasonable=is_reasonable,
        )
