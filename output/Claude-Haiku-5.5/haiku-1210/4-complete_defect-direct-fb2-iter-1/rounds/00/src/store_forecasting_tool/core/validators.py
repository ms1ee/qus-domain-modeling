"""Input validation: range checks, logical consistency and industry benchmarks."""

from __future__ import annotations

import math

from .project_models import Project

# Hard limits: values outside these ranges are errors.
NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (1.0, 50000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1e10),
}

# Industry benchmark ranges: values outside these produce warnings.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "avg_item_price": (20.0, 80.0),
    "conversion_rate": (0.20, 0.45),
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.03, 0.06),
    "commission_rate": (0.0, 0.05),
    "platform_fee_rate": (0.0, 0.18),
}


def validate_range(value: float, low: float, high: float, label: str) -> str | None:
    """Return an error message if ``value`` is outside ``[low, high]``."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{label} must be a number."
    if not math.isfinite(number) or number < low or number > high:
        return f"{label} must be between {low} and {high}."
    return None


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). A project is usable when ``errors`` is empty.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in NUMERIC_RANGES.items():
        value = getattr(project, field_name)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            errors.append(f"{field_name} must be a finite number.")
            continue
        if value < low or value > high:
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}].")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios sum to {variable_ratio:.2f} (>= 1); the store can never be profitable."
        )
    elif variable_ratio > 0.75:
        warnings.append(
            f"Variable cost ratios sum to {variable_ratio:.2f}; contribution margin is very thin."
        )

    if project.categories:
        if any(float(v) < 0 for v in project.categories.values()):
            errors.append("Category ratios must not be negative.")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}; they will be normalized to 1.0."
            )
    else:
        warnings.append("No category composition provided; a neutral category match is assumed.")

    for field_name, (low, high) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if isinstance(value, (int, float)) and math.isfinite(value) and not (low <= value <= high):
            warnings.append(
                f"{field_name}={value} is outside the industry benchmark range [{low}, {high}]."
            )

    if project.conversion_rate * project.daily_customers < 1.0:
        warnings.append("Expected fewer than one in-store order per day with these inputs.")

    potential_revenue = project.daily_customers * project.avg_item_price * 30
    fixed_labor_rent = project.monthly_rent + project.monthly_labor_cost
    if potential_revenue > 0 and fixed_labor_rent > potential_revenue * 0.8:
        warnings.append(
            "Rent plus labor exceed 80% of the maximum potential monthly revenue; check the inputs."
        )

    if not str(project.city).strip():
        warnings.append("City is not provided.")

    return errors, warnings
