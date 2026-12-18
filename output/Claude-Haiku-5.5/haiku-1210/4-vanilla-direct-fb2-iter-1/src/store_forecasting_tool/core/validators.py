"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

# field: (min, max, label)
FIELD_RANGES: Dict[str, Tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "Longitude (degrees)"),
    "latitude": (-90.0, 90.0, "Latitude (degrees)"),
    "avg_item_price": (1.0, 500.0, "Average item price (CNY)"),
    "daily_customers": (0.0, 100000.0, "Daily passenger flow (exposed customers)"),
    "conversion_rate": (0.0, 1.0, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 1.0, "Packaging cost ratio"),
    "monthly_rent": (0.0, 1000000.0, "Monthly rent (CNY)"),
    "monthly_labor_cost": (0.0, 1000000.0, "Monthly labor cost (CNY)"),
    "monthly_marketing_cost": (0.0, 1000000.0, "Monthly marketing cost (CNY)"),
    "commission_rate": (0.0, 0.5, "Commission rate"),
    "platform_fee_rate": (0.0, 0.5, "Platform service fee rate"),
    "initial_investment": (0.0, 100000000.0, "Initial investment (CNY)"),
}

SIMULATION_RANGES: Dict[str, Tuple[float, float, str]] = {
    "subsidy_rate": (0.0, 0.5, "Platform subsidy rate"),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient"),
    "category_influence": (0.5, 1.5, "Category influence factor"),
}

# field: (benchmark low, benchmark high, label)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.08, 0.30, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.35, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "Packaging cost ratio"),
    "commission_rate": (0.03, 0.10, "Commission rate"),
    "platform_fee_rate": (0.00, 0.06, "Platform service fee rate"),
}

# lon min, lon max, lat min, lat max (mainland China approximate bounds)
CHINA_BOUNDS = (73.0, 135.0, 3.0, 54.0)
CATEGORY_SUM_TOLERANCE = 0.01


def check_value(field_name: str, value: Any) -> Optional[str]:
    """Return an error message if the value is invalid for the field, otherwise None."""
    if field_name in FIELD_RANGES:
        low, high, label = FIELD_RANGES[field_name]
    elif field_name in SIMULATION_RANGES:
        low, high, label = SIMULATION_RANGES[field_name]
    else:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{label}: '{value}' is not a number"
    if not math.isfinite(number) or number < low or number > high:
        return f"{label} must be between {low:g} and {high:g} (got {number:g})"
    return None


def check_project(project: Any) -> Tuple[List[str], List[str]]:
    """Run range, logical and benchmark checks. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name in FIELD_RANGES:
        message = check_value(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    categories = project.categories or {}
    if not categories:
        errors.append("At least one category ratio is required.")
    elif any(float(v) < 0 for v in categories.values()):
        errors.append("Category ratios must not be negative.")
    else:
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"Category ratios sum to {total:.1%}; they will be normalized to 100%."
            )

    for field_name, (low, high, label) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low or value > high:
            warnings.append(
                f"{label} is {value:.1%}, outside the industry benchmark "
                f"{low:.0%}-{high:.0%}."
            )

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios total {variable_ratio:.1%}, which is at or above 100% of revenue."
        )
    elif variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.1%}; unit contribution is very thin."
        )

    lon_min, lon_max, lat_min, lat_max = CHINA_BOUNDS
    if not (lon_min <= project.longitude <= lon_max and lat_min <= project.latitude <= lat_max):
        warnings.append("Coordinates lie outside the typical mainland China range; please verify.")

    if float(project.conversion_rate) > 0 and float(project.daily_customers) == 0:
        warnings.append("Conversion rate is set but daily passenger flow is zero.")

    if float(project.initial_investment) == 0:
        warnings.append("Initial investment is zero; payback period will be zero.")

    return errors, warnings
