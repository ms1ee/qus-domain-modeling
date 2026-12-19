"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

import math

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

NON_NEGATIVE_FIELDS = (
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)

# field -> (benchmark low, benchmark high, label)
BENCHMARKS = {
    "conversion_rate": (0.20, 0.45, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.38, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.08, "Packaging cost ratio"),
    "commission_rate": (0.10, 0.25, "Commission rate"),
    "platform_fee_rate": (0.00, 0.08, "Platform fee rate"),
}

PRICE_RANGE = (5.0, 500.0)
ELASTICITY_RANGE = (0.0, 5.0)
SUBSIDY_RANGE = (0.0, 0.30)


def _finite(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def validate_project(project) -> list[str]:
    """Validate a project.

    Raises ValueError listing every hard error. Returns a list of warnings
    (logical consistency prompts and benchmark comparisons) otherwise.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    if not (_finite(project.latitude) and -90 <= float(project.latitude) <= 90):
        errors.append("Latitude must be between -90 and 90.")
    if not (_finite(project.longitude) and -180 <= float(project.longitude) <= 180):
        errors.append("Longitude must be between -180 and 180.")

    if not str(project.city).strip():
        warnings.append("City is empty; location-based insights may be less accurate.")
    if not str(project.area).strip():
        warnings.append("Region (area) is empty.")
    if not str(project.business_circle_type).strip():
        warnings.append("Business district type is empty; default location factor will be used.")

    for field_name in NON_NEGATIVE_FIELDS:
        if float(getattr(project, field_name)) < 0:
            errors.append(f"{field_name} must not be negative.")

    if float(project.daily_customers) <= 0:
        errors.append("daily_customers must be greater than 0.")

    price = float(project.avg_item_price)
    if price <= 0:
        errors.append("avg_item_price must be greater than 0.")
    elif not PRICE_RANGE[0] <= price <= PRICE_RANGE[1]:
        warnings.append(
            f"Average item price {price:.2f} is outside the typical range "
            f"{PRICE_RANGE[0]:.0f}-{PRICE_RANGE[1]:.0f}; please confirm."
        )

    for field_name in RATIO_FIELDS:
        value = float(getattr(project, field_name))
        if not 0 <= value <= 1:
            errors.append(f"{field_name} must be between 0 and 1 (e.g. 0.35 for 35%).")

    subsidy = float(project.platform_subsidy_rate)
    if not SUBSIDY_RANGE[0] <= subsidy <= SUBSIDY_RANGE[1]:
        warnings.append("Platform subsidy rate is unusually high (above 30%).")

    elasticity = float(project.price_elasticity)
    if not ELASTICITY_RANGE[0] <= elasticity <= ELASTICITY_RANGE[1]:
        warnings.append("Price elasticity coefficient is outside the 0-5 range.")

    if float(project.category_influence_factor) <= 0:
        errors.append("category_influence_factor must be greater than 0.")

    categories = dict(project.categories or {})
    if not categories:
        errors.append("At least one category with a ratio is required.")
    else:
        for cat_name, ratio in categories.items():
            if not 0 <= float(ratio) <= 1:
                errors.append(f"Category '{cat_name}' ratio must be between 0 and 1.")
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f} instead of 1.00; they will be normalised."
            )

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 1:
        errors.append(
            "Variable cost ratios (ingredient, packaging, commission, platform fee) "
            "add up to 100% or more, leaving no contribution margin."
        )
    elif variable_ratio > 0.70:
        warnings.append("Variable cost ratios exceed 70% of revenue; margins will be very thin.")

    if float(project.initial_investment) == 0:
        warnings.append("Initial investment is zero; payback period will be 0 months.")

    for field_name, (low, high, label) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low or value > high:
            warnings.append(
                f"{label} {value:.1%} is outside the industry benchmark "
                f"{low:.0%}-{high:.0%}."
            )

    if errors:
        raise ValueError("Invalid project: " + "; ".join(errors))
    return warnings
