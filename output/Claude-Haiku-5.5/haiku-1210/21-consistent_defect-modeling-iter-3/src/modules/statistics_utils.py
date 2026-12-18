"""Statistical helpers for the fairness report (pure standard library)."""

import math
from dataclasses import dataclass, field
from typing import Optional

SIGNIFICANCE_LEVEL = 0.05


def dept_code(employee_id):
    """Department code is the first two digits of the employee ID."""
    return str(employee_id)[:2]


@dataclass
class StatisticalTest:
    """Result of a single statistical test."""

    test_type: str
    statistic: Optional[float] = None
    p_value: Optional[float] = None
    degrees_of_freedom: Optional[int] = None
    note: str = ""

    @property
    def evaluated(self):
        return self.p_value is not None

    @property
    def consistent_with_randomness(self):
        return self.p_value is not None and self.p_value > SIGNIFICANCE_LEVEL


@dataclass
class DepartmentRow:
    """Department-level comparison used by the chi-square test."""

    code: str
    headcount: int
    proportion: float
    expected: float
    observed: int


@dataclass
class FairnessResult:
    """Complete fairness analysis of a lottery draw."""

    z_test: StatisticalTest
    chi_square_test: StatisticalTest
    population_mean: float
    population_sd: float
    winners_mean: Optional[float]
    winner_count: int
    department_rows: list = field(default_factory=list)

    @property
    def consistent_with_randomness(self):
        return (self.z_test.consistent_with_randomness
                and self.chi_square_test.consistent_with_randomness)


def _gamma_series(a, x):
    """Regularized lower incomplete gamma P(a, x) via series expansion."""
    term = 1.0 / a
    total = term
    ap = a
    for _ in range(10000):
        ap += 1.0
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-15:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_continued_fraction(a, x):
    """Regularized upper incomplete gamma Q(a, x) via continued fraction."""
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 10000):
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
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_survival(x, df):
    """Return P(X >= x) for a chi-square distribution with df degrees of freedom."""
    if x <= 0 or df <= 0:
        return 1.0
    a = df / 2.0
    half_x = x / 2.0
    if half_x < a + 1.0:
        q = 1.0 - _gamma_series(a, half_x)
    else:
        q = _gamma_continued_fraction(a, half_x)
    return min(max(q, 0.0), 1.0)


def _z_test(winners_mean, population_mean, population_sd, n):
    name = "Z-test (participation points)"
    if n == 0 or winners_mean is None:
        return StatisticalTest(name, note="No winners available for testing.")
    if population_sd == 0:
        return StatisticalTest(name, note="Zero variance in participation points.")
    z = (winners_mean - population_mean) / (population_sd / math.sqrt(n))
    p = math.erfc(abs(z) / math.sqrt(2.0))
    p = min(max(p, 0.0), 1.0)
    return StatisticalTest(name, statistic=z, p_value=p)


def _chi_square(employees, winners):
    total = len(employees)
    headcount = {}
    for employee in employees:
        code = dept_code(employee["employee_id"])
        headcount[code] = headcount.get(code, 0) + 1

    observed = {code: 0 for code in headcount}
    for winner in winners:
        code = dept_code(winner["employee_id"])
        observed[code] = observed.get(code, 0) + 1

    n = len(winners)
    rows = []
    for code in sorted(headcount):
        proportion = headcount[code] / total
        rows.append(DepartmentRow(
            code=code,
            headcount=headcount[code],
            proportion=proportion,
            expected=n * proportion,
            observed=observed.get(code, 0),
        ))

    name = "Chi-square test (department winner ratio)"
    if n == 0:
        return rows, StatisticalTest(name, note="No winners available for testing.")
    if len(headcount) < 2:
        return rows, StatisticalTest(name, note="At least two departments are required.")

    chi2 = sum((row.observed - row.expected) ** 2 / row.expected
               for row in rows if row.expected > 0)
    df = len(headcount) - 1
    p = chi2_survival(chi2, df)
    return rows, StatisticalTest(name, statistic=chi2, p_value=p, degrees_of_freedom=df)


def compute_fairness(employees, winners):
    """Compute the Z-test on participation points and the department chi-square test.

    employees: full list of employee dicts (keys: name, employee_id, score, tenure)
    winners: flattened list of winner records across all prizes
    """
    total = len(employees)
    values = [float(e["score"]) for e in employees]
    population_mean = sum(values) / total if total else 0.0
    population_sd = math.sqrt(sum((v - population_mean) ** 2 for v in values) / total) if total else 0.0

    n = len(winners)
    winners_mean = (sum(float(w["score"]) for w in winners) / n) if n else None

    z_test = _z_test(winners_mean, population_mean, population_sd, n)
    rows, chi_test = _chi_square(employees, winners)

    return FairnessResult(
        z_test=z_test,
        chi_square_test=chi_test,
        population_mean=population_mean,
        population_sd=population_sd,
        winners_mean=winners_mean,
        winner_count=n,
        department_rows=rows,
    )
