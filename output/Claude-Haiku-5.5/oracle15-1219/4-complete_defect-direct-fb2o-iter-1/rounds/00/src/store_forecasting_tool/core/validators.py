"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math

from .project_models import Project

DAYS_PER_MONTH = 30

# Industry-standard benchmark ranges (low, high) for critical metrics.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "conversion_rate": (0.20, 0.60),
    "avg_item_price": (15.0, 120.0),
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.0, 0.25),
    "platform_fee_rate": (0.0, 0.06),
}

# Hard range checks (inclusive). Violations are errors.
VALUE_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.5, 5000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
}

CATEGORY_SUM_TOLERANCE = 0.01


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). A project with errors must not be analyzed.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")
    if not str(project.city).strip():
        errors.append("City must not be empty.")

    for field_name, (low, high) in VALUE_RANGES.items():
        value = getattr(project, field_name)
        if value is None or (isinstance(value, float) and math.isnan(value)):
            errors.append(f"{field_name} is missing.")
        elif not low <= value <= high:
            errors.append(
                f"{field_name}={value} is outside the allowed range [{low}, {high}]."
            )

    categories = project.categories or {}
    if categories:
        for cat_name, ratio in categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' ratio {ratio} must be within [0, 1].")
        total = sum(categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"Category proportions sum to {total:.2f}, expected 1.00."
            )
    else:
        warnings.append("No category composition provided.")

    for field_name, (low, high) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if not low <= value <= high:
            warnings.append(
                f"{field_name}={value} is outside the industry benchmark [{low}, {high}]."
            )

    rate_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if rate_sum >= 1.0:
        errors.append(
            f"Variable cost ratios add up to {rate_sum:.2f}, which leaves no margin."
        )
    elif rate_sum >= 0.8:
        warnings.append(
            f"Variable cost ratios add up to {rate_sum:.2f}; the margin is very thin."
        )

    revenue_estimate = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if revenue_estimate > 0 and fixed_costs > revenue_estimate:
        warnings.append(
            "Fixed monthly costs exceed the estimated monthly revenue "
            f"({fixed_costs:,.0f} > {revenue_estimate:,.0f})."
        )
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is zero, so no orders will be forecast.")

    return errors, warnings


def validate_or_raise(project: Project) -> list[str]:
    """Validate a project, raising ValueError on errors. Returns the warnings."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
