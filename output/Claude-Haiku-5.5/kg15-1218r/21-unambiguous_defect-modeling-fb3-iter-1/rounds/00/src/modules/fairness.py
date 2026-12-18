"""Fairness statistics for lottery results, implemented with the standard library.

Tests:
  1. One-sample two-sided t-test: mean participation points of winners vs overall mean.
  2. Chi-square goodness-of-fit test: department distribution of winners vs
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
POINTS_TEST_NAME = "One-sample t-test (participation points)"
DEPARTMENT_TEST_NAME = "Chi-square goodness-of-fit test (department)"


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
            self.points_t_test(employees, winners),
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
            verdict = f"The result deviates significantly from the expected distribution ({names})."
        elif len(computed) < len(tests):
            is_reasonable = False
            verdict = "Only part of the fairness tests could be computed; the result cannot be fully verified."
        else:
            is_reasonable = True
            verdict = "The result is statistically reasonable: no significant deviation was detected."

        if any(self._is_weighted(result_name) for result_name in results.keys()) or self._has_weighted(results):
            notes.append(
                "Weighted prizes (points-based or tenure-based) intentionally favour some employees, "
                "so deviations from the overall mean or headcount proportions are expected under those rules."
            )
        notes.append(f"Significance level (alpha) = {self.significance_level}.")
        return FairnessReport(
            generated_at=datetime.now(),
            is_reasonable=is_reasonable,
            verdict=verdict,
            tests=tests,
            notes=notes,
        )

    @staticmethod
    def _is_weighted(_name: str) -> bool:
        return False

    @staticmethod
    def _has_weighted(results) -> bool:
        return False

    # ------------------------------------------------------------ test 1
    def points_t_test(self, employees, winners) -> StatisticalTest:
        subject = "Participation points: mean of winners vs overall mean"
        sample = [float(winner["score"]) for winner in winners]
        population = [float(employee["score"]) for employee in employees]
        n = len(sample)
        if n < 2 or not population:
            return StatisticalTest(
                POINTS_TEST_NAME, subject, n, None, None, None, self.significance_level,
                note="Insufficient sample size (at least 2 winners are required).",
            )
        overall_mean = sum(population) / len(population)
        sample_mean = sum(sample) / n
        variance = sum((value - sample_mean) ** 2 for value in sample) / (n - 1)
        standard_error = math.sqrt(variance / n)
        difference = sample_mean - overall_mean
        if standard_error == 0:
            if abs(difference) < 1e-12:
                t_stat = 0.0
            else:
                t_stat = math.copysign(math.inf, difference)
        else:
            t_stat = difference / standard_error
        df = n - 1
        p_value = two_sided_t_p_value(t_stat, df)
        note = f"Winners' mean = {sample_mean:.2f}, overall mean = {overall_mean:.2f}."
        return StatisticalTest(
            POINTS_TEST_NAME, subject, n, _finite(t_stat), float(df), p_value,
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
                "so the chi-square approximation is approximate."
            )
        return StatisticalTest(
            DEPARTMENT_TEST_NAME, subject, n, statistic, float(df), p_value,
            self.significance_level, note=note,
        )


def _department(record: dict) -> str:
    return str(record["employee_id"])[:2]


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def two_sided_t_p_value(t_stat: float, df: float) -> float:
    """Two-sided p-value of Student's t distribution."""
    if math.isinf(t_stat):
        return 0.0
    if t_stat == 0:
        return 1.0
    x = df / (df + t_stat * t_stat)
    return _regularized_incomplete_beta(df / 2.0, 0.5, x)


def chi_square_p_value(statistic: float, df: float) -> float:
    """Upper-tail p-value of the chi-square distribution."""
    if statistic <= 0:
        return 1.0
    return _regularized_upper_gamma(df / 2.0, statistic / 2.0)


def _regularized_incomplete_beta(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    log_bt = (math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
              + a * math.log(x) + b * math.log(1.0 - x))
    bt = math.exp(log_bt)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _beta_continued_fraction(a, b, x) / a
    return 1.0 - bt * _beta_continued_fraction(b, a, 1.0 - x) / b


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAX_ITER + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < EPS:
            break
    return h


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
