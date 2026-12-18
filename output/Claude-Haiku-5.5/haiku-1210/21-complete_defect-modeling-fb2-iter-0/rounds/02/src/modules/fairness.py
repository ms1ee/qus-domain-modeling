"""Fairness analysis: Z-test on participation points and chi-squared test on department winners."""

import datetime
import math
import statistics
from dataclasses import dataclass, field
from typing import List


def get_employee_field(employee, dict_key: str, attr_name: str):
    """Read a field from either an engine dict or an Employee-like object."""
    if isinstance(employee, dict):
        return employee[dict_key]
    return getattr(employee, attr_name)


def get_employee_id(employee) -> str:
    return str(get_employee_field(employee, "employee_id", "employee_id"))


def get_employee_points(employee) -> int:
    return int(get_employee_field(employee, "score", "participation_points"))


def get_employee_name(employee) -> str:
    return str(get_employee_field(employee, "name", "name"))


def get_employee_tenure(employee) -> int:
    return int(get_employee_field(employee, "tenure", "length_of_employment_months"))


def department_code_of(employee_id: str) -> str:
    return str(employee_id)[:2]


def regularized_gamma_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0

    eps = 1e-14
    fpmin = 1e-300
    gln = math.lgamma(a)

    if x < a + 1.0:
        # Series representation for P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(10000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * eps:
                break
        p = total * math.exp(-x + a * math.log(x) - gln)
        return max(0.0, min(1.0, 1.0 - p))

    # Continued fraction (modified Lentz) for Q(a, x).
    b = x + 1.0 - a
    c = 1.0 / fpmin
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < fpmin:
            d = fpmin
        c = b + an / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    q = math.exp(-x + a * math.log(x) - gln) * h
    return max(0.0, min(1.0, q))


def chi_square_survival(statistic: float, degrees_of_freedom: int) -> float:
    """P(X >= statistic) for a chi-squared distribution with the given degrees of freedom."""
    if degrees_of_freedom <= 0:
        return 1.0
    return regularized_gamma_q(degrees_of_freedom / 2.0, statistic / 2.0)


@dataclass
class DepartmentWinnerRatio:
    department_code: str
    headcount: int
    proportion: float
    winner_count: int
    winner_ratio: float
    expected_winners: float = 0.0


@dataclass
class FairnessReport:
    population_size: int
    winner_count: int
    overall_mean_points: float
    winners_mean_points: float
    z_score: float
    p_value: float
    generated_at: datetime.datetime
    note: str = ""
    department_ratios: List[DepartmentWinnerRatio] = field(default_factory=list)
    chi_square: float = 0.0
    chi_square_p_value: float = 1.0
    degrees_of_freedom: int = 0
    chi_square_note: str = ""


class FairnessCalculator:
    """Computes the fairness report for a completed draw."""

    SIGNIFICANCE_LEVEL = 0.05

    @staticmethod
    def collect_unique_winners(results) -> list:
        """Return winners across all prizes, de-duplicated by employee ID (order preserved)."""
        seen = set()
        winners = []
        for prize_winners in results.values():
            for winner in prize_winners:
                employee_id = get_employee_id(winner)
                if employee_id in seen:
                    continue
                seen.add(employee_id)
                winners.append(winner)
        return winners

    def compute(self, employees, results) -> FairnessReport:
        """Compute the Z-test and the chi-squared department test.

        Z = (winners_mean - population_mean) / (sample_std / sqrt(n_winners))
        Chi-squared = sum((O_i - E_i)^2 / E_i), where E_i = n_winners * headcount_i / N,
        with df = number_of_departments - 1. Both p-values are two-tailed / upper-tail.
        """
        population = list(employees)
        population_size = len(population)
        generated_at = datetime.datetime.now()

        if population_size == 0:
            return FairnessReport(
                population_size=0,
                winner_count=0,
                overall_mean_points=0.0,
                winners_mean_points=0.0,
                z_score=0.0,
                p_value=1.0,
                generated_at=generated_at,
                note="No employee data available.",
                department_ratios=[],
                chi_square=0.0,
                chi_square_p_value=1.0,
                degrees_of_freedom=0,
                chi_square_note="No employee data available.",
            )

        population_points = [get_employee_points(e) for e in population]
        overall_mean = statistics.fmean(population_points)
        sample_std = statistics.stdev(population_points) if population_size > 1 else 0.0

        winners = self.collect_unique_winners(results)
        winner_count = len(winners)

        note = ""
        if winner_count == 0:
            winners_mean = 0.0
            z_score = 0.0
            p_value = 1.0
            note = "No winners; Z-test not computed."
        else:
            winner_points = [get_employee_points(w) for w in winners]
            winners_mean = statistics.fmean(winner_points)
            if sample_std == 0:
                z_score = 0.0
                p_value = 1.0
                note = "Participation points have zero variance; Z-test not applicable."
            else:
                standard_error = sample_std / math.sqrt(winner_count)
                z_score = (winners_mean - overall_mean) / standard_error
                p_value = math.erfc(abs(z_score) / math.sqrt(2.0))

        department_ratios = self._department_ratios(population, winners, population_size, winner_count)
        chi_square, chi_p, dof, chi_note = self._chi_square_test(department_ratios, winner_count)

        return FairnessReport(
            population_size=population_size,
            winner_count=winner_count,
            overall_mean_points=overall_mean,
            winners_mean_points=winners_mean,
            z_score=z_score,
            p_value=p_value,
            generated_at=generated_at,
            note=note,
            department_ratios=department_ratios,
            chi_square=chi_square,
            chi_square_p_value=chi_p,
            degrees_of_freedom=dof,
            chi_square_note=chi_note,
        )

    @staticmethod
    def _department_ratios(population, winners, population_size, winner_count):
        headcounts = {}
        for employee in population:
            code = department_code_of(get_employee_id(employee))
            headcounts[code] = headcounts.get(code, 0) + 1

        winner_counts = {}
        for winner in winners:
            code = department_code_of(get_employee_id(winner))
            winner_counts[code] = winner_counts.get(code, 0) + 1

        ratios = []
        for code in sorted(headcounts):
            headcount = headcounts[code]
            proportion = headcount / population_size
            count = winner_counts.get(code, 0)
            ratios.append(
                DepartmentWinnerRatio(
                    department_code=code,
                    headcount=headcount,
                    proportion=proportion,
                    winner_count=count,
                    winner_ratio=(count / winner_count) if winner_count else 0.0,
                    expected_winners=winner_count * proportion,
                )
            )
        return ratios

    @staticmethod
    def _chi_square_test(department_ratios, winner_count):
        """Chi-squared goodness-of-fit: observed department winners vs. expected by headcount."""
        if winner_count == 0:
            return 0.0, 1.0, 0, "No winners; chi-squared test not computed."
        if len(department_ratios) < 2:
            return 0.0, 1.0, 0, "Only one department; chi-squared test not applicable."

        statistic = 0.0
        for ratio in department_ratios:
            expected = ratio.expected_winners
            if expected <= 0:
                continue
            statistic += (ratio.winner_count - expected) ** 2 / expected

        dof = len(department_ratios) - 1
        p_value = chi_square_survival(statistic, dof)
        return statistic, p_value, dof, ""
