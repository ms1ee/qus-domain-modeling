"""Fairness statistics for lottery results, implemented with the standard library.

Tests:
  1. Two-sided Z-test: mean participation points of winners vs overall mean
     (population standard deviation is treated as known, normal approximation).
  2. Chi-squared goodness-of-fit test: department distribution of winners vs
     department headcount proportions.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

SIGNIFICANCE_LEVEL = 0.05
EPS = 3e-12
FPMIN = 1e-300
MAX_ITER = 300
POINTS_TEST_NAME = "Z-test (mean participation points)"
DEPARTMENT_TEST_NAME = "Chi-squared test (department distribution)"


@dataclass
class StatisticalTest:
    test_name: str
    subject: str
    sample_size: int
    statistic: float | None
    degrees_of_freedom: float | None
    p_value: float | None
    significance_level: float = SIGNIFICANCE_LEVEL
    note: str = ""

    @property
    def computed(self) -> bool:
        return self.p_value is not None

    @property
    def passed(self) -> bool:
        """True when the test does not reject fairness at the configured level."""
        return self.computed and self.p_value >= self.significance_level


@dataclass
class FairnessReport:
    generated_at: datetime
    is_reasonable: bool
    verdict: str
    tests: list[StatisticalTest]
    notes: list[str] = field(default_factory=list)


class FairnessAnalyzer:
    """Computes fairness statistics for the winners of a draw."""

    def __init__(self, significance_level: float = SIGNIFICANCE_LEVEL) -> None:
        self.significance_level = significance_level

    def analyze(self, employees, results) -> FairnessReport:
        """employees: full list of employee dicts; results: prize name -> winner dicts."""
        winners = [winner for prize_winners in results.values() for winner in prize_winners]
        tests = [
            self.points_z_test(employees, winners),
            self.department_chi_square_test(employees, winners),
        ]
        notes: list[str] = []
        if not winners:
            notes.append("No winners were drawn, so no fairness statistics could be computed.")

        computed = [test for test in tests if test.computed]
        failed = [test for test in computed if not test.passed]
        if not computed:
            is_reasonable = False
            verdict = "Insufficient data to evaluate the fairness of this draw."
        elif failed:
            is_reasonable = False
            names = "; ".join(test.test_name for test in failed)
            verdict = f"Result NOT reasonable: significant deviation detected in {names}."
        elif len(computed) < len(tests):
            is_reasonable = False
            verdict = "Result NOT reasonable: only part of the fairness tests could be computed."
        else:
            is_reasonable = True
            verdict = "Result reasonable: no significant deviation detected by the statistical tests."

        notes.append(
            "Weighted prizes (points-based or tenure-based) intentionally favour some employees, "
            "so deviations are expected under those rules."
        )
        notes.append(f"Significance level (alpha) = {self.significance_level}.")
        return FairnessReport(
            generated_at=datetime.now(),
            is_reasonable=is_reasonable,
            verdict=verdict,
            tests=tests,
            notes=notes,
        )

    # ------------------------------------------------------------ test 1
    def points_z_test(self, employees, winners) -> StatisticalTest:
        subject = "Participation points: mean of winners vs overall mean"
        sample = [float(winner["score"]) for winner in winners]
        population = [float(employee["score"]) for employee in employees]
        n = len(sample)
        if n < 1 or len(population) < 2:
            return StatisticalTest(
                POINTS_TEST_NAME, subject, n, None, None, None, self.significance_level,
                note="Insufficient data (at least 1 winner and 2 employees are required).",
            )
        overall_mean = sum(population) / len(population)
        population_sd = math.sqrt(
            sum((value - overall_mean) ** 2 for value in population) / len(population)
        )
        sample_mean = sum(sample) / n
        difference = sample_mean - overall_mean
        standard_error = population_sd / math.sqrt(n)
        if standard_error == 0:
            if abs(difference) < 1e-12:
                z_stat = 0.0
            else:
                z_stat = math.copysign(math.inf, difference)
        else:
            z_stat = difference / standard_error
        p_value = two_sided_z_p_value(z_stat)
        note = (
            f"Winners' mean = {sample_mean:.2f}, overall mean = {overall_mean:.2f}, "
            f"population SD = {population_sd:.2f}."
        )
        return StatisticalTest(
            POINTS_TEST_NAME, subject, n, _finite(z_stat), math.inf, p_value,
            self.significance_level, note=note,
        )

    # ------------------------------------------------------------ test 2
    def department_chi_square_test(self, employees, winners) -> StatisticalTest:
        subject = "Department distribution: winners vs headcount proportions"
        n = len(winners)
        total_people = len(employees)
        if n == 0 or total_people == 0:
            return StatisticalTest(
                DEPARTMENT_TEST_NAME, subject, n, None, None, None, self.significance_level,
                note="No winners available for the department test.",
            )
        headcount = Counter(_department(employee) for employee in employees)
        observed = Counter(_department(winner) for winner in winners)
        statistic = 0.0
        cells = 0
        small_cells = 0
        for code, count in headcount.items():
            expected = n * count / total_people
            if expected <= 0:
                continue
            cells += 1
            statistic += (observed.get(code, 0) - expected) ** 2 / expected
            if expected < 5:
                small_cells += 1
        df = cells - 1
        if df < 1:
            return StatisticalTest(
                DEPARTMENT_TEST_NAME, subject, n, None, None, None, self.significance_level,
                note="Only one department is present; the test is not applicable.",
            )
        p_value = chi_square_p_value(statistic, df)
        note = f"Departments compared: {cells}."
        if small_cells:
            note += (
                f" {small_cells} department(s) have an expected count below 5, "
                "so the chi-squared approximation is approximate."
            )
        return StatisticalTest(
            DEPARTMENT_TEST_NAME, subject, n, statistic, float(df), p_value,
            self.significance_level, note=note,
        )


def _department(record: dict) -> str:
    return str(record["employee_id"])[:2]


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def two_sided_z_p_value(z_stat: float) -> float:
    """Two-sided p-value of the standard normal distribution."""
    if math.isinf(z_stat):
        return 0.0
    return math.erfc(abs(z_stat) / math.sqrt(2.0))


def chi_square_p_value(statistic: float, df: float) -> float:
    """Upper-tail p-value of the chi-squared distribution."""
    if statistic <= 0:
        return 1.0
    return _regularized_upper_gamma(df / 2.0, statistic / 2.0)


def _regularized_upper_gamma(a: float, x: float) -> float:
    """Q(a, x) = 1 - P(a, x)."""
    if x <= 0.0:
        return 1.0
    log_prefactor = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        term = 1.0 / a
        total = term
        ap = a
        for _ in range(MAX_ITER * 10):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * EPS:
                break
        lower = total * math.exp(log_prefactor)
        return max(0.0, 1.0 - lower)
    b = x + 1.0 - a
    c = 1.0 / FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, MAX_ITER * 10):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < FPMIN:
            d = FPMIN
        c = b + an / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return math.exp(log_prefactor) * h
