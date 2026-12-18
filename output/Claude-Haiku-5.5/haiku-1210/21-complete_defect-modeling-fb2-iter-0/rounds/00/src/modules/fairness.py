"""Fairness analysis: Z-test on participation points and department winner ratios."""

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


@dataclass
class DepartmentWinnerRatio:
    department_code: str
    headcount: int
    proportion: float
    winner_count: int
    winner_ratio: float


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
        """Compute the Z-test and department ratios.

        Z = (winners_mean - population_mean) / (sample_std / sqrt(n_winners))
        The two-tailed p-value is computed from the standard normal distribution.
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
            count = winner_counts.get(code, 0)
            ratios.append(
                DepartmentWinnerRatio(
                    department_code=code,
                    headcount=headcount,
                    proportion=headcount / population_size,
                    winner_count=count,
                    winner_ratio=(count / winner_count) if winner_count else 0.0,
                )
            )
        return ratios
