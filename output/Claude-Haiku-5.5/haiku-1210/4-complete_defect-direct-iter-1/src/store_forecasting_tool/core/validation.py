"""Range checks, logical consistency checks and industry benchmark comparisons."""
from __future__ import annotations

from typing import List, Tuple

from ..config import DAYS_PER_MONTH
from .project_models import Project

# Industry benchmark ranges for critical metrics (warning only when outside).
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.00, 0.05),
    "platform_fee_rate": (0.12, 0.20),
    "conversion_rate": (0.20, 0.45),
    "platform_subsidy_rate": (0.00, 0.10),
    "price_elasticity": (0.8, 2.0),
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")
    if not (0 < project.avg_item_price <= 1000):
        errors.append("Average item price must be greater than 0 and at most 1000.")
    if project.daily_customers < 0:
        errors.append("Daily customers (exposure base) must not be negative.")
    if not (-180 <= project.longitude <= 180):
        errors.append("Longitude must be between -180 and 180.")
    if not (-90 <= project.latitude <= 90):
        errors.append("Latitude must be between -90 and 90.")

    for field_name in RATIO_FIELDS:
        value = getattr(project, field_name)
        if not (0.0 <= value <= 1.0):
            errors.append(f"{field_name} must be between 0 and 1 (got {value}).")

    for field_name in ("monthly_rent", "monthly_labor_cost", "monthly_marketing_cost", "initial_investment"):
        if getattr(project, field_name) < 0:
            errors.append(f"{field_name} must not be negative.")

    if not (0.0 <= project.platform_subsidy_rate <= 1.0):
        errors.append("Platform subsidy rate must be between 0 and 1.")
    if project.price_elasticity < 0:
        errors.append("Price elasticity coefficient must not be negative.")
    if project.category_influence <= 0:
        errors.append("Category influence factor must be greater than 0.")

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for name, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{name}' proportion must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions must sum to 1.00 (current sum {total:.2f}).")

    # Logical consistency prompts.
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios sum to {variable_ratio:.0%}, leaving less than 10% contribution."
        )
    if not project.city.strip() or not project.area.strip() or not project.business_circle_type.strip():
        warnings.append("City, region and business district type should all be filled in.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")
    expected_monthly_revenue = (
        project.daily_customers * project.conversion_rate * project.avg_item_price * DAYS_PER_MONTH
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if fixed_costs > expected_monthly_revenue > 0:
        warnings.append(
            "Fixed monthly costs exceed the rough revenue estimate (exposure x conversion x price)."
        )

    # Industry benchmark comparisons.
    for field_name, (low, high) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if not (low <= value <= high):
            warnings.append(
                f"{field_name} = {value:g} is outside the industry benchmark range {low:g}-{high:g}."
            )

    return errors, warnings
