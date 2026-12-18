"""Fairness verification: Z-test on participation points and chi-square on departments."""
import datetime
import math
from collections import Counter
from dataclasses import dataclass, field

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness"


@dataclass
class StatisticalTest:
    test_name: str
    statistic: float
    p_value: float
    detail: str = ""

    @property
    def passed(self):
        return self.p_value > SIGNIFICANCE_LEVEL


@dataclass
class FairnessReport:
    generated_at: datetime.datetime
    winner_count: int
    tests: list = field(default_factory=list)
    conclusion: str = ""
    notes: list = field(default_factory=list)


def normal_two_sided_p_value(z_value):
    """Two-sided p-value for a standard normal statistic."""
    return math.erfc(abs(z_value) / math.sqrt(2.0))


def gamma_q(a, x):
    """Regularized upper incomplete gamma function Q(a, x)."""
    if a <= 0:
        raise ValueError("a must be positive")
    if x < 0:
        raise ValueError("x must be non-negative")
    if x == 0:
        return 1.0

    log_prefix = -x + a * math.log(x) - math.lgamma(a)
    if x < a + 1.0:
        # Series representation for P(a, x)
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(10000):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-15:
                break
        p_value = total * math.exp(log_prefix)
        return max(0.0, min(1.0, 1.0 - p_value))

    # Continued fraction (modified Lentz) for Q(a, x)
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
    return max(0.0, min(1.0, math.exp(log_prefix) * h))


def z_test_mean_points(winner_points, population_points):
    """Z-test comparing the mean points of winners with the overall mean."""
    n = len(winner_points)
    population_size = len(population_points)
    mu = sum(population_points) / population_size
    variance = sum((x - mu) ** 2 for x in population_points) / population_size
    sigma = math.sqrt(variance)
    winner_mean = sum(winner_points) / n

    if sigma == 0:
        if winner_mean == mu:
            z_value = 0.0
        else:
            z_value = math.copysign(math.inf, winner_mean - mu)
    else:
        z_value = (winner_mean - mu) / (sigma / math.sqrt(n))

    p_value = normal_two_sided_p_value(z_value)
    return StatisticalTest(
        test_name="Z-test (mean participation points)",
        statistic=z_value,
        p_value=p_value,
        detail=(f"winner mean={winner_mean:.4f}, overall mean={mu:.4f}, "
                f"winner slots n={n}"),
    )


def chi_square_department_test(winner_codes, population_codes):
    """Chi-square goodness-of-fit: department winner counts vs. headcount proportions."""
    population_size = len(population_codes)
    winner_size = len(winner_codes)
    population_counts = Counter(population_codes)
    winner_counts = Counter(winner_codes)
    department_count = len(population_counts)

    if department_count < 2 or winner_size == 0:
        return StatisticalTest(
            test_name="Chi-square test (department)",
            statistic=0.0,
            p_value=1.0,
            detail="not applicable (need at least two departments and one winner)",
        )

    chi2 = 0.0
    for code, headcount in population_counts.items():
        expected = winner_size * headcount / population_size
        observed = winner_counts.get(code, 0)
        chi2 += (observed - expected) ** 2 / expected

    df = department_count - 1
    p_value = gamma_q(df / 2.0, chi2 / 2.0)
    return StatisticalTest(
        test_name="Chi-square test (department)",
        statistic=chi2,
        p_value=p_value,
        detail=f"df={df}, departments={department_count}",
    )


def evaluate_fairness(employees, results):
    """Build a FairnessReport from the full employee list and draw results."""
    winners = [winner for group in results.values() for winner in group]
    report = FairnessReport(
        generated_at=datetime.datetime.now(),
        winner_count=len(winners),
    )

    if not employees:
        report.conclusion = "No employee data; fairness cannot be evaluated."
        return report

    population_points = [e["score"] for e in employees]
    population_codes = [e["employee_id"][:2] for e in employees]

    if not winners:
        report.conclusion = "No winners drawn; fairness cannot be evaluated."
        return report

    winner_points = [w["score"] for w in winners]
    winner_codes = [w["employee_id"][:2] for w in winners]

    report.tests.append(z_test_mean_points(winner_points, population_points))
    report.tests.append(chi_square_department_test(winner_codes, population_codes))

    counts = Counter(w["employee_id"] for w in winners)
    if any(count > 1 for count in counts.values()):
        report.notes.append("Some employees won more than once; each winning slot is counted.")

    if all(test.passed for test in report.tests):
        report.conclusion = CONSISTENT_TEXT
    else:
        report.conclusion = INCONSISTENT_TEXT
    return report
