"""Range checks, logical consistency checks and benchmark comparisons."""
from __future__ import annotations

from .constants import BENCHMARKS, RANGES
from .project_models import Project


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project unusable for analysis;
        warnings are logical consistency prompts and benchmark comparisons.
    """
    errors: list[str] = []
    warnings: list[str] = []

    for label, value in (
        ("Project name", project.name),
        ("City", project.city),
        ("Area (region)", project.area),
        ("Business district type", project.business_circle_type),
    ):
        if not str(value).strip():
            errors.append(f"{label} must not be empty.")

    for name, (low, high) in RANGES.items():
        value = getattr(project, name)
        if value is None or not (low <= value <= high):
            errors.append(f"{name}={value} is outside the allowed range [{low}, {high}].")

    if not project.categories:
        errors.append("At least one product category is required.")
    else:
        if any(ratio < 0 for ratio in project.categories.values()):
            errors.append("Category ratios must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.2f}; they should sum to 1.00.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%}, leaving almost no contribution margin."
        )
    if variable_ratio >= 1.0:
        errors.append("Variable cost ratios must total less than 100% of revenue.")

    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are at the default (0, 0); please confirm the store location.")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is zero, so no orders will be forecast.")

    for name, (low, high, description) in BENCHMARKS.items():
        value = getattr(project, name)
        if value < low or value > high:
            warnings.append(
                f"{description} {value:.1%} is outside the industry benchmark "
                f"{low:.0%}-{high:.0%}."
            )

    return errors, warnings
