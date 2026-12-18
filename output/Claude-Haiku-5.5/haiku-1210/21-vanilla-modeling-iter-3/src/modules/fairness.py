"""Fairness analysis: Z-test on points and chi-square test on departments."""

import math
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
NOT_CONSISTENT_TEXT = "Not statistically consistent with randomness"

_EPS = 3e-12
_FPMIN = 1e-300
_MAX_ITER = 10000


@dataclass
class StatisticalTest:
    """Result of a single statistical test."""

    test_type: str
    statistic: Optional[float]
    p_value: Optional[float]
    is_consistent: Optional[bool]
    details: str = ""
    note: str = ""


@dataclass
class FairnessReport:
    """Fairness report for one lottery."""

    generated_at: datetime
    tests: List[StatisticalTest] = field(default_factory=list)
    conclusion: str = ""


class FairnessAnalyzer:
    """Computes fairness statistics for lottery winners."""

    def analyze(self, employees: List[Dict[str, Any]], results: Dict[str, List[Dict[str, Any]]]) -> FairnessReport:
        winners = self._flatten(results)
        tests = [
            self._z_test(employees, winners),
            self._chi_square_test(employees, winners),
        ]
        return FairnessReport(
            generated_at=datetime.now(),
            tests=tests,
            conclusion=self._conclude(tests),
        )

    @staticmethod
    def _flatten(results: Dict[str, List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        winners: List[Dict[str, Any]] = []
        for prize_winners in (results or {}).values():
            winners.extend(prize_winners)
        return winners

    @staticmethod
    def _department(employee: Dict[str, Any]) -> str:
        return str(employee["employee_id"])[:2]

    def _z_test(self, employees: List[Dict[str, Any]], winners: List[Dict[str, Any]]) -> StatisticalTest:
        test_type = "Z-test: mean participation points of winners vs overall mean"
        if not winners:
            return StatisticalTest(test_type, None, None, None, note="No winners drawn.")
        if len(employees) < 2:
            return StatisticalTest(test_type, None, None, None, note="Population too small (n < 2).")

        all_scores = [float(e["score"]) for e in employees]
        sd = statistics.stdev(all_scores)
        if sd == 0:
            return StatisticalTest(test_type, None, None, None, note="Zero variance in participation points.")

        mean_all = statistics.fmean(all_scores)
        winner_scores = [float(w["score"]) for w in winners]
        mean_winners = statistics.fmean(winner_scores)
        n = len(winners)
        z = (mean_winners - mean_all) / (sd / math.sqrt(n))
        p_value = math.erfc(abs(z) / math.sqrt(2.0))
        consistent = p_value > SIGNIFICANCE_LEVEL
        details = (
            f"Winners' mean points = {mean_winners:.4f}, overall mean points = {mean_all:.4f}, "
            f"z = {z:.4f}, winner entries = {n}"
        )
        return StatisticalTest(test_type, z, p_value, consistent, details=details)

    def _chi_square_test(self, employees: List[Dict[str, Any]], winners: List[Dict[str, Any]]) -> StatisticalTest:
        test_type = "Chi-square test: department winner ratios vs department proportions"
        if not winners:
            return StatisticalTest(test_type, None, None, None, note="No winners drawn.")

        total_population = len(employees)
        n_winners = len(winners)
        population_counts = Counter(self._department(e) for e in employees)
        winner_counts = Counter(self._department(w) for w in winners)

        chi2 = 0.0
        categories = 0
        for code, count in population_counts.items():
            expected = n_winners * count / total_population
            observed = winner_counts.get(code, 0)
            if expected > 0:
                chi2 += (observed - expected) ** 2 / expected
                categories += 1

        df = categories - 1
        if df < 1:
            return StatisticalTest(test_type, None, None, None, note="Only one department; test not applicable.")

        p_value = chi_square_survival(chi2, df)
        consistent = p_value > SIGNIFICANCE_LEVEL
        details = f"chi2 = {chi2:.4f}, df = {df}, departments = {categories}, winner entries = {n_winners}"
        return StatisticalTest(test_type, chi2, p_value, consistent, details=details)

    @staticmethod
    def _conclude(tests: List[StatisticalTest]) -> str:
        computed = [t for t in tests if t.p_value is not None]
        if not computed:
            return "Insufficient data to assess randomness"
        if all(t.is_consistent for t in computed):
            return CONSISTENT_TEXT
        return NOT_CONSISTENT_TEXT + " (p <= 0.05 in at least one test)"


def chi_square_survival(x: float, df: int) -> float:
    """P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if x <= 0:
        return 1.0
    return regularized_gamma_q(df / 2.0, x / 2.0)


def regularized_gamma_q(s: float, x: float) -> float:
    """Regularized upper incomplete gamma function Q(s, x)."""
    if s <= 0:
        raise ValueError("s must be positive.")
    if x < 0:
        raise ValueError("x must be non-negative.")
    if x == 0:
        return 1.0
    if x < s + 1.0:
        return 1.0 - _gamma_p_series(s, x)
    return _gamma_q_continued_fraction(s, x)


def _gamma_p_series(s: float, x: float) -> float:
    ap = s
    total = 1.0 / s
    delta = total
    for _ in range(_MAX_ITER):
        ap += 1.0
        delta *= x / ap
        total += delta
        if abs(delta) < abs(total) * _EPS:
            break
    return total * math.exp(-x + s * math.log(x) - math.lgamma(s))


def _gamma_q_continued_fraction(s: float, x: float) -> float:
    b = x + 1.0 - s
    c = 1.0 / _FPMIN
    d = 1.0 / b
    h = d
    for i in range(1, _MAX_ITER):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < _FPMIN:
            d = _FPMIN
        c = b + an / c
        if abs(c) < _FPMIN:
            c = _FPMIN
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < _EPS:
            break
    return math.exp(-x + s * math.log(x) - math.lgamma(s)) * h
