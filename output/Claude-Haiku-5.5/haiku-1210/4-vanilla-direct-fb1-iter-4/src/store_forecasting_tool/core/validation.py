"""Range checks, logical consistency checks and benchmark comparisons for inputs."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .constants import BENCHMARKS

FIELD_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.5, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.0, 5.0),
}


def check_field_value(field: str, value) -> Optional[str]:
    """Return an error message if the value is invalid for the field, else None."""
    if field not in FIELD_RANGES:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field} must be a number"
    if math.isnan(number):
        return f"{field} must be a number"
    low, high = FIELD_RANGES[field]
    if number < low or number > high:
        return f"{field} must be between {low:g} and {high:g}"
    return None


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    for field in FIELD_RANGES:
        value = getattr(project, field, None)
        if value is None:
            errors.append(f"{field} is missing")
            continue
        err = check_field_value(field, value)
        if err:
            errors.append(err)

    if not str(getattr(project, "name", "")).strip():
        errors.append("Store name must not be empty")

    categories = getattr(project, "categories", {}) or {}
    if not categories:
        errors.append("At least one category is required")
    else:
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}; they are normalized to 1.0 in the forecast"
            )

    variable_sum = (
        _num(project, "ingredient_cost_ratio")
        + _num(project, "packaging_cost_ratio")
        + _num(project, "commission_rate")
        + _num(project, "platform_fee_rate")
    )
    if variable_sum >= 1.0:
        errors.append(
            "Ingredient, packaging, commission and platform fee ratios add up to "
            f"{variable_sum:.0%}, leaving no contribution margin"
        )

    for field, (low, high) in BENCHMARKS.items():
        if field not in FIELD_RANGES:
            continue
        value = getattr(project, field, None)
        if value is None or check_field_value(field, value):
            continue
        if not low <= float(value) <= high:
            warnings.append(
                f"{field} = {float(value):.2f} is outside the industry benchmark "
                f"range {low:.2f}-{high:.2f}"
            )

    if _num(project, "daily_customers") == 0:
        warnings.append("Daily customer exposure is zero; no orders can be forecast")
    if _num(project, "initial_investment") == 0:
        warnings.append("Initial investment is zero; payback period is not meaningful")
    if _num(project, "conversion_rate") > 0 and _num(project, "conversion_rate") < 0.2:
        warnings.append("Order conversion rate below 20% is unusually low for a satellite store")

    return errors, warnings


def _num(project, field: str) -> float:
    try:
        return float(getattr(project, field, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0
