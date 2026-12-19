"""Fairness analysis of lottery results using statistical tests."""

from dataclasses import dataclass, field
from datetime import datetime

from utils.stats_utils import chi_square_test, mean, one_sample_t_test


@dataclass
class StatisticalTest:
    test_name: str
    statistic: float
    p_value: float


@dataclass
class DepartmentRow:
    code: str
    headcount: int
    headcount_ratio: float
    winner_count: int
    winner_ratio: float


@dataclass
class FairnessReport:
    generated_at: datetime
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    is_reasonable: bool
    conclusion: str
    tests: list = field(default_factory=list)
    department_rows: list = field(default_factory=list)


class FairnessAnalyzer:
    """Compares winners against the full population.

    - Mean participation points of winners vs. the overall mean: one-sample t-test.
    - Winner counts per department vs. expected counts from headcount proportions:
      chi-square goodness-of-fit test.
    The result is considered reasonable when both p-values are >= 0.05.
    """

    SIGNIFICANCE_LEVEL = 0.05
    MIN_EXPECTED_COUNT = 5

    def analyze(self, employees, results):
        winners = [winner for group in results.values() for winner in group]
        generated_at = datetime.now()

        if not employees or not winners:
            return FairnessReport(
                generated_at=generated_at,
                winner_count=len(winners),
                winner_mean_points=0.0,
                overall_mean_points=0.0,
                is_reasonable=False,
                conclusion="No winners were drawn; fairness cannot be evaluated.",
            )

        overall_mean = mean([float(e["score"]) for e in employees])
        winner_scores = [float(w["score"]) for w in winners]
        winner_mean = mean(winner_scores)

        t_stat, t_p = one_sample_t_test(winner_scores, overall_mean)
        mean_test = StatisticalTest(
            "One-sample t-test (winner points vs. overall mean)", t_stat, t_p)

        headcount = {}
        for emp in employees:
            code = emp["employee_id"][:2]
            headcount[code] = headcount.get(code, 0) + 1
        winner_counts = {}
        for winner in winners:
            code = winner["employee_id"][:2]
            winner_counts[code] = winner_counts.get(code, 0) + 1

        total_employees = len(employees)
        total_winners = len(winners)
        rows = []
        observed = []
        expected = []
        small_expected = []
        for code in sorted(headcount):
            hc = headcount[code]
            ratio = hc / total_employees
            wc = winner_counts.get(code, 0)
            exp_count = total_winners * ratio
            observed.append(wc)
            expected.append(exp_count)
            if exp_count < self.MIN_EXPECTED_COUNT:
                small_expected.append(code)
            rows.append(DepartmentRow(code, hc, ratio, wc, wc / total_winners))

        chi2, df, dept_p = chi_square_test(observed, expected)
        dept_test = StatisticalTest(
            f"Chi-square goodness-of-fit (winner counts vs. department proportions, df={df})",
            chi2, dept_p)

        mean_ok = t_p >= self.SIGNIFICANCE_LEVEL
        dept_ok = dept_p >= self.SIGNIFICANCE_LEVEL
        is_reasonable = mean_ok and dept_ok

        conclusion_parts = []
        if is_reasonable:
            conclusion_parts.append(
                "Winner points and department distribution are statistically consistent "
                "with the overall population (both p-values >= 0.05). Result: REASONABLE.")
        else:
            failed = []
            if not mean_ok:
                failed.append("mean participation points of winners differ significantly "
                              "from the overall mean")
            if not dept_ok:
                failed.append("department winner distribution differs significantly from "
                              "department proportions")
            conclusion_parts.append("Significant deviation detected: " + "; ".join(failed)
                                    + ". Result: NEEDS REVIEW.")
        conclusion_parts.append(
            "Note: prizes using points-based or tenure-based weighting are designed to favour "
            "higher values, so a deviation in those dimensions is expected by design.")
        if small_expected:
            conclusion_parts.append(
                "Note: expected winner counts are below 5 for departments "
                + ", ".join(small_expected) + "; the chi-square approximation is weak.")
        if len(winners) < 2:
            conclusion_parts.append("Note: fewer than two winners; the t-test is not meaningful.")

        return FairnessReport(
            generated_at=generated_at,
            winner_count=total_winners,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            is_reasonable=is_reasonable,
            conclusion=" ".join(conclusion_parts),
            tests=[mean_test, dept_test],
            department_rows=rows,
        )
