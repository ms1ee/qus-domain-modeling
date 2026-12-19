"""Statistical fairness analysis: Z-test, chi-squared test and randomness verdict."""

import math
import statistics
from collections import Counter

from modules.employee_list import department_of

SIGNIFICANCE_LEVEL = 0.05
_FPMIN = 1e-300


class FairnessAnalyzer:
    """Computes fairness statistics for a lottery draw."""

    def analyze(self, employees: list, winners: list) -> dict:
        """Return mean points, Z-test, chi-squared test, department ratios and verdict.

        ``employees`` is the full list; ``winners`` are the unique winners.
        """
        overall_scores = [employee["score"] for employee in employees]
        winner_scores = [winner["score"] for winner in winners]
        overall_mean = statistics.fmean(overall_scores) if overall_scores else None
        winner_mean = statistics.fmean(winner_scores) if winner_scores else None
        z_score, p_value = self.z_test(winner_scores, overall_scores)
        departments = self.department_ratios(employees, winners)
        chi_square, chi_df, chi_p_value = self.chi_square_test(departments,
                                                               len(winners))
        verdict = self.randomness_verdict(p_value, chi_p_value)
        return {
            "overall_mean": overall_mean,
            "winner_mean": winner_mean,
            "z_score": z_score,
            "p_value": p_value,
            "chi_square": chi_square,
            "chi_df": chi_df,
            "chi_p_value": chi_p_value,
            "verdict": verdict,
            "departments": departments,
        }

    @staticmethod
    def z_test(sample: list, population: list):
        """One-sample Z-test of the sample mean against the population mean.

        Returns (z_score, two_sided_p_value), or (None, None) when not applicable.
        """
        n = len(sample)
        if n == 0 or len(population) < 2:
            return None, None
        sigma = statistics.pstdev(population)
        if sigma == 0:
            return None, None
        population_mean = statistics.fmean(population)
        standard_error = sigma / math.sqrt(n)
        z_score = (statistics.fmean(sample) - population_mean) / standard_error
        p_value = math.erfc(abs(z_score) / math.sqrt(2))  # two-sided
        return z_score, p_value

    @staticmethod
    def chi_square_test(departments: list, total_winners: int):
        """Chi-squared goodness-of-fit test of department winner counts against
        the expected counts (total winners x department population proportion).

        Returns (chi_square, degrees_of_freedom, p_value) or (None, None, None).
        """
        if total_winners == 0 or len(departments) < 2:
            return None, None, None
        chi_square = 0.0
        for row in departments:
            expected = total_winners * row["population_ratio"]
            if expected <= 0:
                continue
            chi_square += (row["winners"] - expected) ** 2 / expected
        df = len(departments) - 1
        p_value = FairnessAnalyzer._chi2_survival(chi_square, df)
        return chi_square, df, p_value

    @staticmethod
    def randomness_verdict(z_p_value, chi_p_value) -> str:
        """Automatic randomness marking: PASS when no available test rejects
        randomness at the significance level, otherwise FAIL."""
        p_values = [p for p in (z_p_value, chi_p_value) if p is not None]
        if not p_values:
            return "N/A"
        return "PASS" if all(p >= SIGNIFICANCE_LEVEL for p in p_values) else "FAIL"

    @staticmethod
    def department_ratios(employees: list, winners: list) -> list:
        """Return per-department population and winner ratios."""
        total_people = len(employees)
        total_winners = len(winners)
        headcount = Counter(department_of(e["employee_id"]) for e in employees)
        winner_counts = Counter(department_of(w["employee_id"]) for w in winners)
        rows = []
        for code in sorted(headcount):
            population_ratio = headcount[code] / total_people if total_people else 0.0
            winner_ratio = (winner_counts.get(code, 0) / total_winners
                            if total_winners else 0.0)
            rows.append({
                "code": code,
                "headcount": headcount[code],
                "population_ratio": population_ratio,
                "winners": winner_counts.get(code, 0),
                "winner_ratio": winner_ratio,
            })
        return rows

    # ------------------------------------------------ chi-squared survival
    @staticmethod
    def _chi2_survival(x: float, df: int) -> float:
        """P(X >= x) for a chi-squared distribution with ``df`` degrees of freedom."""
        if x <= 0:
            return 1.0
        return FairnessAnalyzer._gamma_q(df / 2.0, x / 2.0)

    @staticmethod
    def _gamma_q(a: float, x: float) -> float:
        """Regularized upper incomplete gamma function Q(a, x)."""
        if x <= 0:
            return 1.0
        log_prefix = -x + a * math.log(x) - math.lgamma(a)
        if x < a + 1.0:
            # Series expansion for P(a, x); Q = 1 - P.
            total = 1.0 / a
            term = total
            ap = a
            for _ in range(500):
                ap += 1.0
                term *= x / ap
                total += term
                if abs(term) < abs(total) * 1e-14:
                    break
            p_value = total * math.exp(log_prefix)
            return max(0.0, min(1.0, 1.0 - p_value))
        # Continued fraction (modified Lentz) for Q(a, x).
        b = x + 1.0 - a
        c = 1.0 / _FPMIN
        d = 1.0 / b
        h = d
        for i in range(1, 500):
            an = -i * (i - a)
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
            if abs(delta - 1.0) < 1e-14:
                break
        return max(0.0, min(1.0, math.exp(log_prefix) * h))
