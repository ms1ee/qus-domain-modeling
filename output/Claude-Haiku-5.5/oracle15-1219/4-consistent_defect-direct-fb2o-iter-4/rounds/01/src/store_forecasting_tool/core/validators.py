"""Range checks, logical consistency checks, and industry benchmarks."""

from __future__ import annotations

import math

from .project_models import Project

CATEGORY_SUM_TOLERANCE = 0.01

# field -> (min, max, unit description)
NUMERIC_RANGES: dict[str, tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "degrees"),
    "latitude": (-90.0, 90.0, "degrees"),
    "avg_item_price": (1.0, 1000.0, "CNY"),
    "daily_customers": (0.0, 100000.0, "people/day"),
    "conversion_rate": (0.0, 1.0, "fraction"),
    "ingredient_cost_ratio": (0.0, 1.0, "fraction of revenue"),
    "packaging_cost_ratio": (0.0, 0.5, "fraction of revenue"),
    "monthly_rent": (0.0, 10000000.0, "CNY/month"),
    "monthly_labor_cost": (0.0, 10000000.0, "CNY/month"),
    "monthly_marketing_cost": (0.0, 5000000.0, "CNY/month"),
    "commission_rate": (0.0, 0.5, "fraction of revenue"),
    "platform_fee_rate": (0.0, 0.5, "fraction of revenue"),
    "initial_investment": (0.0, 100000000.0, "CNY"),
}

# Industry benchmark ranges: field -> (low, high, label)
BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "conversion_rate": (0.30, 0.50, "Order conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.36, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "Packaging cost ratio"),
    "commission_rate": (0.10, 0.25, "Commission rate"),
    "platform_fee_rate": (0.03, 0.10, "Platform fee rate"),
}

BUSINESS_CIRCLE_TYPES = (
    "CBD",
    "Office park",
    "Commercial street",
    "Transport hub",
    "University",
    "Residential",
    "Other",
)


def range_errors(project: Project) -> list[str]:
    """Return range-check errors for numeric and category fields."""
    errors: list[str] = []
    for name, (low, high, unit) in NUMERIC_RANGES.items():
        value = getattr(project, name)
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors.append(f"{name} must be numeric")
            continue
        if not math.isfinite(number):
            errors.append(f"{name} must be a finite number")
        elif not low <= number <= high:
            errors.append(f"{name}={number} is outside the allowed range [{low}, {high}] ({unit})")
    for cat_name, ratio in project.categories.items():
        if not 0.0 <= float(ratio) <= 1.0:
            errors.append(f"category '{cat_name}' ratio {ratio} must be within [0, 1]")
    for text_field in ("name", "city", "area", "business_circle_type"):
        if not str(getattr(project, text_field)).strip():
            errors.append(f"{text_field} must not be empty")
    return errors


def consistency_errors(project: Project) -> list[str]:
    """Return logical-consistency errors that make the project unusable."""
    errors: list[str] = []
    if not project.categories:
        errors.append("at least one category ratio is required")
    else:
        total = sum(float(r) for r in project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            errors.append(f"category ratios must sum to 1.0 (current sum {total:.3f})")
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"variable cost ratios sum to {variable_ratio:.1%}, which leaves no contribution margin"
        )
    return errors


def benchmark_warnings(project: Project) -> list[str]:
    """Compare critical metrics with industry benchmarks."""
    warnings: list[str] = []
    for name, (low, high, label) in BENCHMARKS.items():
        value = float(getattr(project, name))
        if not low <= value <= high:
            warnings.append(
                f"{label} {value:.1%} is outside the industry benchmark {low:.0%}-{high:.0%}"
            )
    return warnings


def logical_warnings(project: Project) -> list[str]:
    """Return logical consistency prompts that do not block saving."""
    warnings: list[str] = []
    if project.business_circle_type.strip().lower() not in {t.lower() for t in BUSINESS_CIRCLE_TYPES}:
        warnings.append(
            f"business district type '{project.business_circle_type}' is not a standard type"
        )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if 0.8 <= variable_ratio < 1.0:
        warnings.append(
            f"variable cost ratios sum to {variable_ratio:.1%}, leaving a very thin contribution margin"
        )
    if project.daily_customers <= 0 and project.conversion_rate > 0:
        warnings.append("daily customers is zero, so no orders can be forecast")
    if project.monthly_rent <= 0:
        warnings.append("monthly rent is zero; please confirm this is intended")
    return warnings


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors block saving/analysis; warnings are advisory.
    """
    errors = range_errors(project) + consistency_errors(project)
    warnings = logical_warnings(project) + benchmark_warnings(project)
    return errors, warnings
