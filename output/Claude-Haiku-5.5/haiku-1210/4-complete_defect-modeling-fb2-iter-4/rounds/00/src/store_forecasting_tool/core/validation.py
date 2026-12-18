"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .project_models import NUMERIC_FIELDS, Project

# field name -> (min value, max value, human readable label)
RANGE_RULES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0, "Longitude (degrees)"),
    "latitude": (-90.0, 90.0, "Latitude (degrees)"),
    "avg_item_price": (0.01, 1000.0, "Average item price (CNY)"),
    "daily_customers": (0.0, 100000.0, "Daily passing customers (traffic)"),
    "conversion_rate": (0.0, 1.0, "Order conversion rate (0-1)"),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio (0-1)"),
    "packaging_cost_ratio": (0.0, 1.0, "Packaging cost ratio (0-1)"),
    "monthly_rent": (0.0, 10000000.0, "Monthly rent (CNY)"),
    "monthly_labor_cost": (0.0, 10000000.0, "Monthly labor cost (CNY)"),
    "monthly_marketing_cost": (0.0, 10000000.0, "Monthly marketing cost (CNY)"),
    "commission_rate": (0.0, 1.0, "Commission rate (0-1)"),
    "platform_fee_rate": (0.0, 1.0, "Platform fee rate (0-1)"),
    "initial_investment": (0.0, 100000000.0, "Initial investment (CNY)"),
    "category_ratio": (0.0, 1.0, "Category proportion (0-1)"),
    "subsidy_rate": (0.0, 0.5, "Platform subsidy rate (0-0.5)"),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient (0-5)"),
    "category_influence_factor": (0.0, 5.0, "Category influence factor (0-5)"),
}

TEXT_LABELS: Dict[str, str] = {
    "name": "Store name",
    "city": "City",
    "area": "Region / area",
    "business_circle_type": (
        "Business district type (e.g. commercial, office, residential, "
        "university, transport hub, tourist, mall, community, industrial)"
    ),
}

# Industry-standard benchmark values used for comparison and suggestions.
BENCHMARKS: Dict[str, float] = {
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "gross_profit_margin": 0.65,
    "conversion_rate": 0.30,
    "rent_to_revenue": 0.10,
    "labor_to_revenue": 0.25,
    "payback_months": 24.0,
    "variable_cost_ratio_limit": 0.80,
}


def field_label(name: str) -> str:
    """Return a readable label for a project field."""
    if name in TEXT_LABELS:
        return TEXT_LABELS[name]
    if name in RANGE_RULES:
        return RANGE_RULES[name][2]
    return name


def validate_field(name: str, value: Any) -> Optional[str]:
    """Range-check a single numeric value. Returns an error message or None."""
    if name not in RANGE_RULES:
        return None
    low, high, label = RANGE_RULES[name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{label}: '{value}' is not a valid number."
    if number != number:  # NaN check
        return f"{label}: value must be a number."
    if number < low or number > high:
        return f"{label}: {number} is outside the allowed range [{low}, {high}]."
    return None


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Validate a project. Returns a dict with ``errors`` and ``warnings`` lists."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Store name must not be empty.")

    for field in NUMERIC_FIELDS:
        message = validate_field(field, getattr(project, field))
        if message:
            errors.append(message)

    if not project.city.strip():
        warnings.append("City is empty.")
    if not project.area.strip():
        warnings.append("Region / area is empty.")
    if not project.business_circle_type.strip():
        warnings.append("Business district type is empty.")

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for cat_name, ratio in project.categories.items():
            message = validate_field("category_ratio", ratio)
            if message:
                errors.append(f"Category '{cat_name}': {message}")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.3f}; they will be normalized to 1."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.95:
        errors.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of price; "
            "the store cannot earn a positive contribution."
        )
    elif variable_ratio > BENCHMARKS["variable_cost_ratio_limit"]:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of price, "
            "above the typical benchmark of "
            f"{BENCHMARKS['variable_cost_ratio_limit']:.0%}."
        )

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} is above the "
            f"benchmark of {BENCHMARKS['ingredient_cost_ratio']:.0%}."
        )
    if project.packaging_cost_ratio > BENCHMARKS["packaging_cost_ratio"]:
        warnings.append(
            f"Packaging cost ratio {project.packaging_cost_ratio:.0%} is above the "
            f"benchmark of {BENCHMARKS['packaging_cost_ratio']:.0%}."
        )
    if project.conversion_rate > BENCHMARKS["conversion_rate"]:
        warnings.append(
            f"Order conversion rate {project.conversion_rate:.0%} is above the typical "
            f"benchmark of {BENCHMARKS['conversion_rate']:.0%}; check the assumption."
        )
    if project.initial_investment <= 0:
        warnings.append("Initial investment is zero; payback period will be 0.")

    return {"errors": errors, "warnings": warnings}
