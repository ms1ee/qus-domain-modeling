"""Range checks and logical consistency prompts for project inputs."""
from dataclasses import dataclass
from typing import List

from ..core.benchmarks import BENCHMARKS

INVALID_NAME_CHARS = '/\\:*?"<>|'


@dataclass(frozen=True)
class ValidationRule:
    """Numeric range rule for a project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str


RANGE_RULES = (
    ValidationRule("longitude", -180.0, 180.0, "longitude must be between -180 and 180"),
    ValidationRule("latitude", -90.0, 90.0, "latitude must be between -90 and 90"),
    ValidationRule("avg_item_price", 0.01, 1000.0, "average item price (CNY) looks unrealistic"),
    ValidationRule("daily_customers", 0.0, 50000.0, "daily customer exposure out of plausible range"),
    ValidationRule("conversion_rate", 0.0, 1.0, "conversion rate must be a fraction between 0 and 1"),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "ingredient cost ratio must be a fraction between 0 and 1"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "packaging cost ratio must be a fraction between 0 and 0.5"),
    ValidationRule("commission_rate", 0.0, 0.5, "commission rate must be a fraction between 0 and 0.5"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "platform fee rate must be a fraction between 0 and 0.5"),
    ValidationRule("monthly_rent", 0.0, 1000000.0, "monthly rent (CNY) out of plausible range"),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0, "monthly labour cost (CNY) out of plausible range"),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, "monthly marketing cost (CNY) out of plausible range"),
    ValidationRule("initial_investment", 0.0, 100000000.0, "initial investment (CNY) out of plausible range"),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "platform subsidy rate must be between 0 and 0.5"),
    ValidationRule("price_elasticity", 0.0, 5.0, "price elasticity coefficient must be between 0 and 5"),
    ValidationRule("category_influence_factor", 0.1, 3.0, "category influence factor must be between 0.1 and 3"),
    ValidationRule("holiday_multiplier", 1.0, 3.0, "holiday volume multiplier must be between 1 and 3"),
)


def validate_project(project) -> List[str]:
    """Return a list of human-readable validation messages (ERROR / WARNING prefixed).

    An empty list means the project passes all checks.
    """
    messages: List[str] = []

    name = str(project.name)
    if not name:
        messages.append("ERROR: store name must not be empty")
    elif any(ch in name for ch in INVALID_NAME_CHARS):
        messages.append("ERROR: store name contains characters not allowed in file names")

    for rule in RANGE_RULES:
        value = getattr(project, rule.field_name, None)
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            messages.append(f"ERROR: {rule.field_name}={value!r} is not a number")
            continue
        if not (rule.min_value <= numeric <= rule.max_value):
            messages.append(
                f"ERROR: {rule.field_name}={numeric} outside [{rule.min_value}, {rule.max_value}] - {rule.message}"
            )

    if not project.categories:
        messages.append("ERROR: at least one product category is required")
    else:
        values = list(project.categories.values())
        if any(v < 0 for v in values):
            messages.append("ERROR: category proportions must not be negative")
        total = sum(values)
        if abs(total - 1.0) > 0.01:
            messages.append(f"WARNING: category proportions sum to {total:.2f}; expected 1.00")

    variable_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_total >= 1.0:
        messages.append(
            f"WARNING: variable cost ratios total {variable_total * 100:.1f}% of price; "
            "unit contribution is not positive"
        )

    if project.platform_subsidy_rate > 0 and project.price_elasticity == 0:
        messages.append("WARNING: platform subsidy has no volume effect when price elasticity is 0")

    if not project.business_circle_type.strip():
        messages.append("WARNING: business district type is empty; default location factor 1.0 will be used")

    ingredient_bench = BENCHMARKS["ingredient_cost_ratio"].value
    if project.ingredient_cost_ratio > ingredient_bench:
        messages.append(
            f"WARNING: ingredient cost ratio {project.ingredient_cost_ratio:.2f} is above the "
            f"{ingredient_bench:.2f} benchmark"
        )

    packaging_bench = BENCHMARKS["packaging_cost_ratio"].value
    if project.packaging_cost_ratio > packaging_bench:
        messages.append(
            f"WARNING: packaging cost ratio {project.packaging_cost_ratio:.2f} is above the "
            f"{packaging_bench:.2f} benchmark"
        )

    conversion_bench = BENCHMARKS["conversion_rate"].value
    if project.conversion_rate < conversion_bench:
        messages.append(
            f"WARNING: conversion rate {project.conversion_rate:.2f} is below the "
            f"{conversion_bench:.2f} benchmark"
        )

    return messages
