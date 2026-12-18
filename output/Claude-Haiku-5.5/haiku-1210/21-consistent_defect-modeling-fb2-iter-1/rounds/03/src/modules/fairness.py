"""Fairness statistics: Z-test on participation points and chi-square test on departments."""

import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

SIGNIFICANCE_LEVEL = 0.05


@dataclass
class DepartmentStat:
    code: str
    headcount: int
    headcount_ratio: float
    winner_count: int
    winner_ratio: float


@dataclass
class FairnessReport:
    winner_count: int
    winner_mean_points: float
    overall_mean_points: float
    z_value: float
    z_test_p_value: float
    chi_square_value: float
    degrees_of_freedom: int
    chi_square_p_value: float
    consistent_with_randomness: bool
    department_stats: list = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.now)


class FairnessCalculator:
    """Computes the fairness report for a set of unique winners."""

    def compute(self, employees, winners):
        total = len(employees)
        all_scores = [float(e["score"]) for e in employees]
        winner_scores = [float(w["score"]) for w in winners]

        overall_mean = _mean(all_scores)
        winner_mean = _mean(winner_scores)
        z_value, z_p = self.z_test(winner_scores, all_scores)

        headcounts = _count_departments(employees)
        winner_counts = _count_departments(winners)
        codes = sorted(headcounts)
        n_winners = len(winners)

        observed = [winner_counts.get(code, 0) for code in codes]
        expected = [n_winners * headcounts[code] / total if total else 0.0 for code in codes]
        chi2, df, chi_p = self.chi_square(observed, expected)

        stats = []
        for code in codes:
            head = headcounts[code]
            won = winner_counts.get(code, 0)
            stats.append(
                DepartmentStat(
                    code=code,
                    headcount=head,
                    headcount_ratio=head / total if total else 0.0,
                    winner_count=won,
                    winner_ratio=won / n_winners if n_winners else 0.0,
                )
            )

        consistent = z_p > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL
        return FairnessReport(
            winner_count=n_winners,
            winner_mean_points=winner_mean,
            overall_mean_points=overall_mean,
            z_value=z_value,
            z_test_p_value=z_p,
            chi_square_value=chi2,
            degrees_of_freedom=df,
            chi_square_p_value=chi_p,
            consistent_with_randomness=consistent,
            department_stats=stats,
            generated_at=datetime.now(),
        )

    @staticmethod
    def z_test(sample, population):
        """Two-sided one-sample Z-test of the sample mean against the population mean.

        Returns (z, p_value). The population standard deviation is estimated
        with the sample (n-1) formula.
        """
        m = len(sample)
        n = len(population)
        if m == 0 or n < 2:
            return 0.0, 1.0
        mu = _mean(population)
        variance = sum((x - mu) ** 2 for x in population) / (n - 1)
        sd = math.sqrt(variance)
        sample_mean = _mean(sample)
        if sd == 0.0:
            if sample_mean == mu:
                return 0.0, 1.0
            return math.copysign(math.inf, sample_mean - mu), 0.0
        z = (sample_mean - mu) / (sd / math.sqrt(m))
        p_value = math.erfc(abs(z) / math.sqrt(2.0))
        return z, p_value

    @staticmethod
    def chi_square(observed, expected):
        """Pearson chi-square goodness-of-fit statistic.

        Returns (chi2, degrees_of_freedom, p_value). Categories with expected
        count 0 are ignored.
        """
        chi2 = 0.0
        categories = 0
        for obs, exp in zip(observed, expected):
            if exp > 0:
                chi2 += (obs - exp) ** 2 / exp
                categories += 1
        df = categories - 1
        if df <= 0:
            return chi2, max(df, 0), 1.0
        p_value = _regularized_upper_gamma(df / 2.0, chi2 / 2.0)
        return chi2, df, p_value


def _mean(values):
    return sum(values) / len(values) if values else 0.0


def _count_departments(people):
    return Counter(person["employee_id"][:2] for person in people)


def _regularized_upper_gamma(a, x):
    """Upper regularized incomplete gamma Q(a, x), used as the chi-square survival function."""
    if x <= 0.0:
        return 1.0
    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series expansion for the lower regularized gamma P(a, x).
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(100000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        p_lower = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_lower))
    # Continued fraction (modified Lentz) for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 100000):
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))
