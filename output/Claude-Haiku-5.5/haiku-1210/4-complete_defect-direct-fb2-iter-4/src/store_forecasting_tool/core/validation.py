"""Range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

from typing import List, Optional, Tuple

from .project_models import Project

CATEGORY_RATIO_TOLERANCE = 0.01

RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

# Industry benchmark ranges for critical metrics: (low, high)
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.05),
    "conversion_rate": (0.20, 0.40),
    "commission_rate": (0.05, 0.20),
    "platform_fee_rate": (0.00, 0.06),
    "platform_subsidy_rate": (0.00, 0.10),
    "price_elasticity": (1.0, 2.0),
}


def check_range(field_name: str, value: float, low: float, high: float) -> Optional[str]:
    """Return an error message when ``value`` falls outside ``[low, high]``."""
    if value != value:  # NaN check
        return f"{field_name} is not a valid number."
    if value < low or value > high:
        return f"{field_name} = {value} is outside the allowed range [{low}, {high}]."
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are hard range violations
    or logically impossible setups; warnings are benchmark deviations and
    consistency prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        message = check_range(field_name, float(getattr(project, field_name)), low, high)
        if message:
            errors.append(message)

    if not project.categories:
        warnings.append(
            "No category composition provided; a neutral category match of 1.0 is used."
        )
    else:
        values = list(project.categories.values())
        if any(value < 0 for value in values):
            errors.append("Category ratios must not be negative.")
        total = sum(values)
        if abs(total - 1.0) > CATEGORY_RATIO_TOLERANCE:
            warnings.append(
                f"Category ratios sum to {total:.2%}; they will be normalised for the forecast."
            )

    for field_name, (low, high) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low or value > high:
            warnings.append(
                f"{field_name} = {value:.3f} is outside the industry benchmark range "
                f"[{low}, {high}]."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios add up to 100% or more of revenue; the store cannot be profitable."
        )
    elif variable_ratio >= 0.85:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, leaving very little contribution margin."
        )

    if project.platform_subsidy_rate > 0.15:
        warnings.append(
            "Platform subsidy rate above 15% is unusually high and may not be sustainable."
        )
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is 0; no orders will be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; the payback period will be 0 months.")
    if project.monthly_rent == 0:
        warnings.append("Monthly rent is 0; please confirm whether rent is really free.")

    return errors, warnings
