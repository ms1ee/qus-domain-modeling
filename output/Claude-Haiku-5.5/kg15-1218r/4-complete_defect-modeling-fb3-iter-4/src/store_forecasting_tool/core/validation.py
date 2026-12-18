"""Parameter range checks, logical consistency checks, and benchmark prompts."""

from __future__ import annotations

from typing import Any

from .benchmarks import check_benchmark


def _check_range(
    errors: list[str], label: str, value: Any, low: float, high: float
) -> None:
    """Append an error if value is outside [low, high] (NaN also fails)."""
    try:
        ok = low <= float(value) <= high
    except (TypeError, ValueError):
        ok = False
    if not ok:
        errors.append(f"{label} ({value}) must be between {low} and {high}.")


def validate_project(project: Any) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project unusable; warnings are
        logical-consistency prompts and benchmark comparisons.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")
    for label, text in (
        ("City", project.city),
        ("Region", project.area),
        ("Business district type", project.business_circle_type),
    ):
        if not str(text).strip():
            errors.append(f"{label} must not be empty.")

    # Geographic coordinates.
    _check_range(errors, "Longitude", project.longitude, -180.0, 180.0)
    _check_range(errors, "Latitude", project.latitude, -90.0, 90.0)

    # Traffic and price.
    _check_range(errors, "Average item price", project.avg_item_price, 0.01, 100000.0)
    _check_range(errors, "Daily potential customers", project.daily_customers, 0.0, 1000000.0)
    _check_range(errors, "Order conversion rate", project.conversion_rate, 0.0, 1.0)

    # Cost ratios (share of revenue).
    _check_range(errors, "Ingredient cost ratio", project.ingredient_cost_ratio, 0.0, 1.0)
    _check_range(errors, "Packaging cost ratio", project.packaging_cost_ratio, 0.0, 1.0)
    _check_range(errors, "Commission rate", project.commission_rate, 0.0, 1.0)
    _check_range(errors, "Platform fee rate", project.platform_fee_rate, 0.0, 1.0)

    # Fixed monthly costs and investment.
    _check_range(errors, "Monthly rent", project.monthly_rent, 0.0, 1e9)
    _check_range(errors, "Monthly labor cost", project.monthly_labor_cost, 0.0, 1e9)
    _check_range(errors, "Monthly marketing cost", project.monthly_marketing_cost, 0.0, 1e9)
    _check_range(errors, "Initial investment", project.initial_investment, 0.0, 1e9)

    # Forecast parameters.
    _check_range(errors, "Platform subsidy rate", project.platform_subsidy_rate, 0.0, 0.5)
    _check_range(errors, "Price elasticity coefficient", project.price_elasticity_coefficient, 0.0, 5.0)
    _check_range(errors, "Category influence factor", project.category_influence_factor, 0.1, 3.0)
    _check_range(errors, "Depreciation years", project.depreciation_years, 0.5, 10.0)

    # Category composition.
    if not project.categories:
        errors.append("At least one category with a proportion is required.")
    else:
        total = 0.0
        for cat_name, ratio in project.categories.items():
            _check_range(errors, f"Category '{cat_name}' proportion", ratio, 0.0, 1.0)
            total += float(ratio)
        if abs(total - 1.0) > 0.01:
            errors.append(
                f"Category proportions must sum to 100% (current total {total:.1%})."
            )

    # Logical consistency prompts.
    variable_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_total >= 0.8:
        warnings.append(
            f"Variable cost ratios add up to {variable_total:.1%} of revenue, leaving "
            "very little margin for fixed costs."
        )
    if project.conversion_rate > 0.8:
        warnings.append("Order conversion rate above 80% is unusually high.")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is 0%, so no orders will be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be reported as 0.")
    if project.categories and len(project.categories) == 1:
        warnings.append("Only one category is defined; check whether the composition is complete.")

    # Benchmark prompts.
    for metric, value in (
        ("ingredient_cost_ratio", project.ingredient_cost_ratio),
        ("packaging_cost_ratio", project.packaging_cost_ratio),
        ("commission_rate", project.commission_rate),
        ("platform_fee_rate", project.platform_fee_rate),
        ("conversion_rate", project.conversion_rate),
    ):
        message = check_benchmark(metric, value)
        if message:
            warnings.append(f"Benchmark: {message}")

    return errors, warnings


def require_valid_project(project: Any) -> list[str]:
    """Raise ValueError when the project has errors; otherwise return warnings."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
