"""Parameter range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .project_models import Project

KNOWN_BUSINESS_CIRCLES = ("commercial", "office", "university", "tourist", "residential", "mixed")


@dataclass
class ParameterValidationRule:
    parameter_name: str
    min_value: float
    max_value: float
    benchmark_value: float


VALIDATION_RULES: List[ParameterValidationRule] = [
    ParameterValidationRule("avg_item_price", 5.0, 500.0, 35.0),
    ParameterValidationRule("daily_customers", 0.0, 5000.0, 400.0),
    ParameterValidationRule("conversion_rate", 0.0, 1.0, 0.5),
    ParameterValidationRule("ingredient_cost_ratio", 0.10, 0.60, 0.32),
    ParameterValidationRule("packaging_cost_ratio", 0.0, 0.15, 0.04),
    ParameterValidationRule("monthly_rent", 0.0, 500000.0, 30000.0),
    ParameterValidationRule("monthly_labor_cost", 0.0, 500000.0, 45000.0),
    ParameterValidationRule("monthly_marketing_cost", 0.0, 200000.0, 5000.0),
    ParameterValidationRule("commission_rate", 0.0, 0.30, 0.05),
    ParameterValidationRule("platform_fee_rate", 0.0, 0.30, 0.02),
    ParameterValidationRule("initial_investment", 0.0, 10000000.0, 500000.0),
    ParameterValidationRule("platform_subsidy_rate", 0.0, 0.50, 0.05),
    ParameterValidationRule("price_elasticity", 0.0, 5.0, 1.5),
    ParameterValidationRule("category_influence_factor", 0.1, 3.0, 1.0),
]


def validate_project(project: Project) -> List[str]:
    """Return a list of human-readable validation messages (empty when all is fine)."""
    messages: List[str] = []

    for rule in VALIDATION_RULES:
        value = float(getattr(project, rule.parameter_name))
        if value < rule.min_value or value > rule.max_value:
            messages.append(
                f"[range] {rule.parameter_name}={value:g} is outside the allowed range "
                f"[{rule.min_value:g}, {rule.max_value:g}]."
            )
        elif rule.benchmark_value and abs(value - rule.benchmark_value) / abs(rule.benchmark_value) > 0.5:
            messages.append(
                f"[benchmark] {rule.parameter_name}={value:g} deviates more than 50% from the "
                f"industry benchmark {rule.benchmark_value:g}."
            )

    if not -90.0 <= float(project.latitude) <= 90.0:
        messages.append("[range] latitude must be between -90 and 90.")
    if not -180.0 <= float(project.longitude) <= 180.0:
        messages.append("[range] longitude must be between -180 and 180.")

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 0.9:
        messages.append(
            f"[consistency] Variable cost ratios total {variable_ratio:.0%}, leaving very little "
            "contribution margin."
        )

    if project.categories:
        total = sum(max(0.0, float(v)) for v in project.categories.values())
        if total > 0 and abs(total - 1.0) > 0.01 and abs(total - 100.0) > 0.5:
            messages.append(
                f"[consistency] Category proportions sum to {total:g}; they will be normalised."
            )

    if str(project.business_circle_type).strip().lower() not in KNOWN_BUSINESS_CIRCLES:
        messages.append(
            "[consistency] Unknown business district type; a location factor of 1.0 will be used."
        )

    return messages
