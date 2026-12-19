"""Range checks, logical consistency prompts and industry benchmark comparisons."""

from __future__ import annotations

from .project_models import Project

# (low, high, description) industry-standard benchmark ranges for critical metrics.
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38, "food cost is usually 28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging is usually 2%-6% of revenue"),
    "commission_rate": (0.0, 0.10, "commission is usually 0%-10% of revenue"),
    "platform_fee_rate": (0.0, 0.06, "platform fees are usually 0%-6% of revenue"),
    "conversion_rate": (0.15, 0.45, "in-store conversion is usually 15%-45%"),
}

# Hard range limits: field -> (low, high, label)
RANGE_LIMITS = {
    "longitude": (-180.0, 180.0, "Longitude"),
    "latitude": (-90.0, 90.0, "Latitude"),
    "avg_item_price": (0.01, 1000.0, "Average item price"),
    "daily_customers": (0.0, 1_000_000.0, "Daily customers"),
    "conversion_rate": (0.0, 1.0, "Conversion rate"),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 1.0, "Packaging cost ratio"),
    "monthly_rent": (0.0, 100_000_000.0, "Monthly rent"),
    "monthly_labor_cost": (0.0, 100_000_000.0, "Monthly labor cost"),
    "monthly_marketing_cost": (0.0, 100_000_000.0, "Monthly marketing cost"),
    "commission_rate": (0.0, 1.0, "Commission rate"),
    "platform_fee_rate": (0.0, 1.0, "Platform fee rate"),
    "initial_investment": (0.0, 1_000_000_000.0, "Initial investment"),
}


def check_range(field: str, value: float) -> str | None:
    """Return an error message if value is outside the allowed range for field."""
    low, high, label = RANGE_LIMITS[field]
    if value < low or value > high:
        return f"{label} must be between {low:g} and {high:g} (got {value:g})"
    return None


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns a tuple (errors, warnings). Errors make the project invalid,
    warnings are logical consistency prompts or benchmark deviations.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Store name must not be empty")
    if not project.city:
        errors.append("City must not be empty")

    for field in RANGE_LIMITS:
        message = check_range(field, float(getattr(project, field)))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category is required")
    else:
        for cat, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{cat}' ratio must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.02:
            warnings.append(f"Category proportions sum to {total:.2f}, expected 1.00")

    variable_ratio_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio_total >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio_total:.0%}, leaving very little margin"
        )
    if project.avg_item_price < 10:
        warnings.append("Average item price is unusually low (< 10 CNY)")
    if project.daily_customers == 0:
        warnings.append("Daily customers is zero; no orders can be forecast")
    if project.conversion_rate > 0.6:
        warnings.append("Conversion rate above 60% is unusually optimistic")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0")

    for field, (low, high, desc) in INDUSTRY_BENCHMARKS.items():
        value = float(getattr(project, field))
        if value < low or value > high:
            warnings.append(
                f"{field} = {value:.1%} is outside the industry benchmark "
                f"({low:.0%}-{high:.0%}): {desc}"
            )

    return errors, warnings
