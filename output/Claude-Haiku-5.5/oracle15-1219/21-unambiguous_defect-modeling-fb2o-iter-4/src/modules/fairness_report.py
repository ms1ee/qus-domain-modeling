"""Fairness analysis of lottery results.

- Points: z-test comparing the winners' mean participation points with the
  overall mean, using the overall population standard deviation.
- Departments: chi-squared goodness-of-fit test comparing winners per
  department with the department headcount proportions.
"""

import math
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from utils.stats import chi_square_survival

SIGNIFICANCE_LEVEL = 0.05
POINTS_TEST_NAME = "Z-test"
DEPARTMENT_TEST_NAME = "Chi-squared test"


def department_of(emp):
    """Department code: explicit 'department' key, otherwise first 2 digits of employee_id."""
    dept = emp.get("department")
    if dept:
        return str(dept)
    return str(emp["employee_id"])[:2]


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    headcount_ratio: float
    winners: int
    winner_ratio: float


@dataclass
class FairnessReport:
    generated_at: datetime
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    points_test_name: str
    points_test_statistic: float
    points_p_value: float
    department_test_name: str
    department_test_statistic: float
    department_p_value: float
    department_degrees_of_freedom: int
    department_rows: list = field(default_factory=list)
    is_reasonable: bool = False


def two_sided_normal_p_value(z_stat):
    """Two-sided p-value of the standard normal distribution."""
    return math.erfc(abs(z_stat) / math.sqrt(2.0))


class FairnessAnalyzer:
    """Builds a FairnessReport from draw results and the full employee list."""

    def analyze(self, results, employees):
        winners_by_id = {}
        for winner_list in results.values():
            for emp in winner_list:
                winners_by_id.setdefault(str(emp["employee_id"]), emp)
        winners = list(winners_by_id.values())
        n = len(winners)

        all_scores = [float(e["score"]) for e in employees]
        overall_mean = statistics.fmean(all_scores) if all_scores else 0.0
        sigma = statistics.pstdev(all_scores) if len(all_scores) > 1 else 0.0

        # Z-test: winners' mean points vs overall mean, sigma from the full list.
        winner_scores = [float(e["score"]) for e in winners]
        winner_mean = statistics.fmean(winner_scores) if n else 0.0
        if n == 0:
            z_stat, points_p = 0.0, 1.0
        elif sigma == 0:
            z_stat = 0.0
            points_p = 1.0 if math.isclose(winner_mean, overall_mean) else 0.0
        else:
            z_stat = (winner_mean - overall_mean) / (sigma / math.sqrt(n))
            points_p = two_sided_normal_p_value(z_stat)

        # Chi-squared goodness-of-fit: winners per department vs headcount proportion.
        total = len(employees)
        headcount = Counter(department_of(e) for e in employees)
        observed = Counter(department_of(e) for e in winners)
        rows = []
        chi2 = 0.0
        expected_cells = 0
        for code in sorted(headcount):
            hc = headcount[code]
            ratio = hc / total if total else 0.0
            obs = observed.get(code, 0)
            expected = n * ratio
            if expected > 0:
                chi2 += (obs - expected) ** 2 / expected
                expected_cells += 1
            rows.append(DepartmentRow(
                code=code,
                headcount=hc,
                headcount_ratio=ratio,
                winners=obs,
                winner_ratio=(obs / n) if n else 0.0,
            ))

        df = expected_cells - 1
        if n == 0 or df < 1:
            chi2, dept_p, df = 0.0, 1.0, max(df, 0)
        else:
            dept_p = chi_square_survival(chi2, df)

        is_reasonable = points_p >= SIGNIFICANCE_LEVEL and dept_p >= SIGNIFICANCE_LEVEL

        return FairnessReport(
            generated_at=datetime.now(),
            winner_count=n,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            points_test_name=POINTS_TEST_NAME,
            points_test_statistic=z_stat,
            points_p_value=points_p,
            department_test_name=DEPARTMENT_TEST_NAME,
            department_test_statistic=chi2,
            department_p_value=dept_p,
            department_degrees_of_freedom=df,
            department_rows=rows,
            is_reasonable=is_reasonable,
        )
