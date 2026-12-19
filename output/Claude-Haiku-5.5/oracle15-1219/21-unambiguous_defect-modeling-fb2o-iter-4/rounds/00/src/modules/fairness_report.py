"""Fairness analysis of lottery results (t-test on points, chi-square on departments)."""

import math
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from utils.stats import chi_square_survival, two_sided_t_p_value

SIGNIFICANCE_LEVEL = 0.05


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
    points_test_statistic: float
    points_p_value: float
    department_test_statistic: float
    department_p_value: float
    department_degrees_of_freedom: int
    department_rows: list = field(default_factory=list)
    is_reasonable: bool = False


class FairnessAnalyzer:
    """Builds a FairnessReport from draw results and the full employee list."""

    def analyze(self, results, employees):
        winners_by_id = {}
        for winner_list in results.values():
            for emp in winner_list:
                winners_by_id.setdefault(emp["employee_id"], emp)
        winners = list(winners_by_id.values())
        n = len(winners)

        overall_mean = statistics.fmean(e["score"] for e in employees) if employees else 0.0

        # One-sample t-test: winners' mean points vs overall mean points.
        winner_scores = [float(e["score"]) for e in winners]
        winner_mean = statistics.fmean(winner_scores) if n else 0.0
        if n < 2:
            t_stat, points_p = 0.0, 1.0
        else:
            sd = statistics.stdev(winner_scores)
            if sd == 0:
                t_stat = 0.0
                points_p = 1.0 if math.isclose(winner_mean, overall_mean) else 0.0
            else:
                t_stat = (winner_mean - overall_mean) / (sd / math.sqrt(n))
                points_p = two_sided_t_p_value(t_stat, n - 1)

        # Chi-square goodness-of-fit: winners per department vs headcount proportion.
        total = len(employees)
        headcount = Counter(e["department"] for e in employees)
        observed = Counter(e["department"] for e in winners)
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
            points_test_statistic=t_stat,
            points_p_value=points_p,
            department_test_statistic=chi2,
            department_p_value=dept_p,
            department_degrees_of_freedom=df,
            department_rows=rows,
            is_reasonable=is_reasonable,
        )
