"""Range checks, logical consistency checks and benchmark comparisons."""

from __future__ import annotations

from typing import List, Tuple

from .benchmarks import BENCHMARKS, RANGE_LIMITS
from .project_models import Project


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns (errors, warnings). Errors make the project unusable; warnings are
    logical-consistency prompts and benchmark comparisons.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")

    # Range checks
    for field_name, (low, high) in RANGE_LIMITS.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            errors.append(
                f"{field_name} = {value:g} is outside the allowed range [{low:g}, {high:g}]."
            )

    # Category composition
    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for cat, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat}' proportion {ratio:g} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalised to 100%."
            )

    # Logical consistency between cost ratios
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios sum to {variable_ratio:.1%}, which leaves no margin."
        )
    elif variable_ratio > 0.85:
        warnings.append(
            f"Variable cost ratios sum to {variable_ratio:.1%}; margin will be very thin."
        )

    expected_orders = project.daily_customers * project.conversion_rate
    if expected_orders < 5:
        warnings.append(
            f"Expected in-store flow is only {expected_orders:.1f} per day; check traffic and conversion."
        )
    if project.avg_item_price > 200:
        warnings.append("Average item price above 200 is unusually high for chain restaurants.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if project.subsidy_rate > 0.20:
        warnings.append("Platform subsidy rate above 20% is unusually high.")

    # Industry benchmarks for input ratios
    for metric, (low, high) in BENCHMARKS.items():
        if not hasattr(project, metric):
            continue
        value = float(getattr(project, metric))
        if value < low:
            warnings.append(
                f"{metric} = {value:.1%} is below the industry benchmark ({low:.1%}-{high:.1%})."
            )
        elif value > high:
            warnings.append(
                f"{metric} = {value:.1%} is above the industry benchmark ({low:.1%}-{high:.1%})."
            )

    return errors, warnings


def format_validation_report(errors: List[str], warnings: List[str]) -> str:
    """Render validation results as printable text."""
    lines = []
    if not errors and not warnings:
        lines.append("Validation passed: no errors or warnings.")
    for err in errors:
        lines.append(f"[ERROR] {err}")
    for warn in warnings:
        lines.append(f"[WARNING] {warn}")
    return "\n".join(lines)
