"""Fairness analysis of lottery results using standard statistical tests."""

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from utils.stats_utils import chi_square_sf, mean, sample_std, two_sided_t_pvalue

SIGNIFICANCE_LEVEL = 0.05


@dataclass
class StatisticalTest:
    name: str
    statistic: Optional[float] = None
    p_value: Optional[float] = None
    significance_level: float = SIGNIFICANCE_LEVEL

    @property
    def applicable(self):
        return self.p_value is not None

    @property
    def passed(self):
        return self.p_value is not None and self.p_value >= self.significance_level


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    proportion: float
    winners: int
    winner_ratio: float


@dataclass
class FairnessReport:
    generated_at: datetime
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    department_rows: List[DepartmentRow] = field(default_factory=list)
    tests: List[StatisticalTest] = field(default_factory=list)
    is_reasonable: bool = False
    conclusion: str = ""


class FairnessAnalyzer:
    """Compares winners against the population.

    - One-sample two-sided t-test: winners' mean participation points versus
      the overall mean of all employees.
    - Chi-square goodness-of-fit test: winners per department versus the
      expected count (department proportion x total winners).
    """

    def analyze(self, employees, winners):
        if not employees:
            raise ValueError("Employee list is empty; cannot analyze fairness.")
        overall_mean = mean([employee["score"] for employee in employees])
        winner_points = [winner["score"] for winner in winners]
        winner_mean = mean(winner_points) if winner_points else 0.0
        total = len(employees)
        winner_total = len(winners)

        headcount = {}
        for employee in employees:
            code = employee["employee_id"][:2]
            headcount[code] = headcount.get(code, 0) + 1
        win_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            win_counts[code] = win_counts.get(code, 0) + 1

        rows = []
        for code in sorted(headcount):
            count = headcount[code]
            wins = win_counts.get(code, 0)
            ratio = wins / winner_total if winner_total else 0.0
            rows.append(DepartmentRow(code, count, count / total, wins, ratio))

        tests = [
            self._points_test(winner_points, overall_mean),
            self._department_test(headcount, win_counts, total, winner_total),
        ]
        applicable = [test for test in tests if test.applicable]
        failed = [test for test in applicable if not test.passed]
        if not applicable:
            is_reasonable = False
            conclusion = ("Not enough winners to run the statistical tests; "
                          "fairness cannot be confirmed.")
        elif failed:
            is_reasonable = False
            conclusion = ("Statistically significant deviation detected in: "
                          + "; ".join(test.name for test in failed)
                          + ". Please review the draw.")
        else:
            is_reasonable = True
            conclusion = ("No statistically significant deviation detected at "
                          f"alpha={SIGNIFICANCE_LEVEL}; the draw results look reasonable.")

        return FairnessReport(
            generated_at=datetime.now(),
            winner_count=winner_total,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            department_rows=rows,
            tests=tests,
            is_reasonable=is_reasonable,
            conclusion=conclusion,
        )

    @staticmethod
    def _points_test(sample, population_mean):
        name = "One-sample t-test (winners' mean points vs overall mean)"
        n = len(sample)
        if n < 2:
            return StatisticalTest(name)
        sample_mean = mean(sample)
        std = sample_std(sample)
        if std == 0:
            if sample_mean == population_mean:
                return StatisticalTest(name, 0.0, 1.0)
            return StatisticalTest(name, math.inf, 0.0)
        t_value = (sample_mean - population_mean) / (std / math.sqrt(n))
        p_value = two_sided_t_pvalue(t_value, n - 1)
        return StatisticalTest(name, t_value, p_value)

    @staticmethod
    def _department_test(headcount, win_counts, total, winner_total):
        name = "Chi-square goodness-of-fit test (department winners vs proportions)"
        k = len(headcount)
        if k < 2 or winner_total == 0:
            return StatisticalTest(name)
        statistic = 0.0
        for code, count in headcount.items():
            expected = winner_total * count / total
            observed = win_counts.get(code, 0)
            statistic += (observed - expected) ** 2 / expected
        p_value = chi_square_sf(statistic, k - 1)
        return StatisticalTest(name, statistic, p_value)
