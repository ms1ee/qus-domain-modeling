"""Fairness analysis: Z-test on participation points and chi-square test on departments."""

from dataclasses import dataclass, field
from datetime import datetime

from modules.employee_list import department_code
from utils.statistics_utils import chi_square_goodness_of_fit, z_test_sample_mean

SIGNIFICANCE_LEVEL = 0.05
CONSISTENT_TEXT = "Statistically consistent with randomness"
INCONSISTENT_TEXT = "Not statistically consistent with randomness (p <= 0.05)"
NOT_APPLICABLE_TEXT = "Not applicable: no winners were drawn."


@dataclass
class FairnessReport:
    generated_at: datetime
    winner_count: int = 0
    winners_mean: float = 0.0
    overall_mean: float = 0.0
    z_score: float = 0.0
    z_test_p_value: float = 1.0
    chi_square_value: float = 0.0
    chi_square_df: int = 0
    chi_square_p_value: float = 1.0
    department_rows: list = field(default_factory=list)
    conclusion: str = NOT_APPLICABLE_TEXT


def unique_winners(results):
    """Return winners across all prizes, each employee counted once."""
    seen = set()
    winners = []
    for prize_winners in results.values():
        for winner in prize_winners or []:
            if winner["employee_id"] not in seen:
                seen.add(winner["employee_id"])
                winners.append(winner)
    return winners


def compute_fairness(employees, results):
    """Compute the fairness report for the given employees and draw results."""
    report = FairnessReport(generated_at=datetime.now())
    if not employees:
        return report
    report.overall_mean = sum(emp["score"] for emp in employees) / len(employees)
    winners = unique_winners(results)
    report.winner_count = len(winners)
    if not winners:
        report.conclusion = NOT_APPLICABLE_TEXT
        return report

    population_scores = [emp["score"] for emp in employees]
    winner_scores = [w["score"] for w in winners]
    report.winners_mean = sum(winner_scores) / len(winner_scores)
    report.z_score, report.z_test_p_value = z_test_sample_mean(winner_scores, population_scores)

    headcounts = {}
    for emp in employees:
        dept = department_code(emp["employee_id"])
        headcounts[dept] = headcounts.get(dept, 0) + 1
    winner_counts = {dept: 0 for dept in headcounts}
    for winner in winners:
        dept = department_code(winner["employee_id"])
        winner_counts[dept] = winner_counts.get(dept, 0) + 1

    total_people = len(employees)
    total_winners = len(winners)
    observed = []
    proportions = []
    rows = []
    for dept in sorted(headcounts):
        proportion = headcounts[dept] / total_people
        observed.append(winner_counts[dept])
        proportions.append(proportion)
        rows.append(
            {
                "department": dept,
                "headcount": headcounts[dept],
                "proportion": proportion,
                "winner_count": winner_counts[dept],
                "winner_ratio": winner_counts[dept] / total_winners,
            }
        )
    report.department_rows = rows
    chi, df, chi_p = chi_square_goodness_of_fit(observed, proportions)
    report.chi_square_value = chi
    report.chi_square_df = df
    report.chi_square_p_value = chi_p

    if report.z_test_p_value > SIGNIFICANCE_LEVEL and chi_p > SIGNIFICANCE_LEVEL:
        report.conclusion = CONSISTENT_TEXT
    else:
        report.conclusion = INCONSISTENT_TEXT
    return report
