"""Range checks, logical consistency checks and benchmark comparisons."""

from __future__ import annotations

from .constants import INDUSTRY_BENCHMARKS, VALID_RANGES, BUSINESS_CIRCLE_TYPES
from .project_models import Project


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``.  Errors indicate values that are
    unusable (out of range or of the wrong type); warnings indicate logical
    inconsistencies or deviations from industry benchmarks.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    # Range checks
    for field_name, (low, high) in VALID_RANGES.items():
        value = getattr(project, field_name, None)
        if not _is_number(value):
            errors.append(f"{field_name} must be a number (got {value!r}).")
            continue
        if not low <= value <= high:
            errors.append(f"{field_name}={value} is outside the valid range [{low}, {high}].")

    # Category structure
    if not project.categories:
        errors.append("At least one product category is required.")
    else:
        total = 0.0
        for cat_name, ratio in project.categories.items():
            if not _is_number(ratio):
                errors.append(f"Category '{cat_name}' ratio must be a number.")
                continue
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' ratio {ratio} must be within [0, 1].")
            total += float(ratio)
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.3f}; they should sum to 1.0.")

    # Logical consistency
    if project.business_circle_type.strip().lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business circle type '{project.business_circle_type}' is not a known type "
            f"({', '.join(BUSINESS_CIRCLE_TYPES)}); a neutral exposure factor will be used."
        )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of price; "
            "the store has very little contribution margin."
        )
    if project.daily_customers == 0:
        warnings.append("Daily customer flow is zero; no orders can be forecast.")
    if project.initial_investment > 0 and project.monthly_rent == 0:
        warnings.append("Initial investment is positive but monthly rent is zero; please confirm.")
    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")

    # Industry benchmarks
    for field_name, (low, high, description) in INDUSTRY_BENCHMARKS.items():
        value = getattr(project, field_name, None)
        if _is_number(value) and not low <= value <= high:
            warnings.append(
                f"Benchmark: {description} is {value:.1%}; industry range is "
                f"{low:.0%}-{high:.0%}."
            )

    return errors, warnings


def ensure_valid(project: Project) -> list[str]:
    """Raise ``ValueError`` when validation errors exist; otherwise return warnings."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
