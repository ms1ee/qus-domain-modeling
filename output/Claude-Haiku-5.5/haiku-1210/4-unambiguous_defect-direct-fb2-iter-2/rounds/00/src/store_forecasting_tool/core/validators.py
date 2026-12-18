"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

import math

from .project_models import Project, normalize_key

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "university",
    "tourist",
    "transport_hub",
    "community",
)

# field: (low, high, description)
BENCHMARKS = {
    "conversion_rate": (0.20, 0.45, "in-store conversion is usually 20%-45%"),
    "ingredient_cost_ratio": (0.28, 0.38, "food cost is usually 28%-38% of price"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging is usually 2%-6% of price"),
    "commission_rate": (0.05, 0.20, "platform commission is usually 5%-20%"),
    "platform_fee_rate": (0.00, 0.08, "platform service fees are usually 0%-8%"),
    "subsidy_rate": (0.00, 0.10, "platform subsidies are usually 0%-10%"),
}

# field: (low, high)
RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 5000.0),
    "daily_customers": (0.0, 200000.0),
    "conversion_rate": (0.001, 1.0),
    "ingredient_cost_ratio": (0.0, 0.9),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1e9),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.5, 1.5),
}


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project unusable; warnings are
        logical-consistency prompts or benchmark deviations.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = float(getattr(project, field_name))
        if math.isnan(value) or value < low or value > high:
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}].")

    if normalize_key(project.business_circle_type) not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a standard type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}); a neutral location factor (1.0) will be used."
        )

    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are (0, 0); please check the longitude and latitude.")

    if not project.categories:
        errors.append("At least one category ratio is required.")
    else:
        if any(float(v) < 0 or float(v) > 1 for v in project.categories.values()):
            errors.append("Each category ratio must be between 0 and 1.")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}, expected 1.00; they will be normalized."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of price; the store has almost no margin. "
            "Please check the cost parameters."
        )

    if project.monthly_labor_cost == 0:
        warnings.append("Monthly labor cost is zero, which is unrealistic for a restaurant.")

    if project.avg_item_price > 0 and project.daily_customers > 0 and project.conversion_rate >= 0.9:
        warnings.append("Conversion rate of 90% or more is unusually high.")

    for field_name, (low, high, note) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low or value > high:
            warnings.append(
                f"{field_name}={value:.3f} is outside the industry benchmark {low:.2f}-{high:.2f} ({note})."
            )

    return errors, warnings
