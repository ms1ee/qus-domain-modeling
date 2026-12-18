"""Range checks, logical consistency checks and industry benchmark prompts."""
from __future__ import annotations

import math

from .project_models import Project, NUMERIC_FIELDS

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

MONEY_FIELDS = (
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)

# (lower, upper, description) industry-standard indicative benchmarks
BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "conversion_rate": (0.15, 0.40, "in-store conversion typically 15%-40%"),
    "ingredient_cost_ratio": (0.25, 0.40, "food cost typically 25%-40% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging typically 2%-6% of revenue"),
    "commission_rate": (0.00, 0.20, "commission typically 0%-20%"),
    "platform_fee_rate": (0.00, 0.08, "platform fee typically 0%-8%"),
}


def benchmark_text(field_name: str) -> str:
    """Return a human-readable benchmark range for a field, or empty string."""
    if field_name not in BENCHMARKS:
        return ""
    lo, hi, _ = BENCHMARKS[field_name]
    return f"{lo * 100:.0f}%-{hi * 100:.0f}%"


def normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    """Scale positive category values so that they sum to 1."""
    positive = {str(k): float(v) for k, v in categories.items() if float(v) > 0}
    total = sum(positive.values())
    if total <= 0:
        raise ValueError("At least one category proportion must be positive.")
    return {k: v / total for k, v in positive.items()}


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). A project with no errors is considered valid.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name in NUMERIC_FIELDS:
        value = getattr(project, field_name)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            errors.append(f"{field_name} must be a finite number.")
    if errors:
        return errors, warnings

    # Physical location range checks
    if not -180.0 <= project.longitude <= 180.0:
        errors.append("longitude must be between -180 and 180.")
    if not -90.0 <= project.latitude <= 90.0:
        errors.append("latitude must be between -90 and 90.")

    # Geographic descriptors
    for field_name in ("city", "area", "business_circle_type"):
        if not str(getattr(project, field_name)).strip():
            warnings.append(f"{field_name} is empty; a default location factor will be used.")

    # Revenue drivers
    if project.avg_item_price <= 0:
        errors.append("avg_item_price must be greater than 0.")
    if project.daily_customers < 0:
        errors.append("daily_customers must not be negative.")
    if not 0.0 < project.conversion_rate <= 1.0:
        errors.append("conversion_rate must be in (0, 1].")

    # Ratio range checks
    for field_name in RATIO_FIELDS:
        if field_name == "conversion_rate":
            continue
        value = getattr(project, field_name)
        if not 0.0 <= value <= 1.0:
            errors.append(f"{field_name} must be between 0 and 1.")

    # Monetary range checks
    for field_name in MONEY_FIELDS:
        if getattr(project, field_name) < 0:
            errors.append(f"{field_name} must not be negative.")

    # Category composition
    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for name, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{name}' ratio must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions must sum to 1.00 (current {total:.2f}).")

    # Logical consistency
    variable_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_sum >= 1.0:
        errors.append("Variable cost ratios add up to 100% or more; the store can never be profitable.")
    elif variable_sum > 0.85:
        warnings.append(f"Variable cost ratios add up to {variable_sum * 100:.0f}% of revenue; margins will be very thin.")
    if project.daily_customers == 0:
        warnings.append("daily_customers is 0; no orders can be forecast.")
    if project.conversion_rate > 0.6:
        warnings.append("conversion_rate is unusually high (above 60%).")
    if project.initial_investment == 0:
        warnings.append("initial_investment is 0; payback period will be reported as 0.")

    # Industry benchmarks
    for field_name, (lo, hi, desc) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < lo or value > hi:
            warnings.append(f"{field_name} = {value:.3f} is outside the benchmark ({desc}).")

    return errors, warnings
