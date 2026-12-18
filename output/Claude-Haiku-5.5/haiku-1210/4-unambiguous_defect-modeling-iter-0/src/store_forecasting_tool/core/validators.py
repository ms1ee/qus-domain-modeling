"""Range checks and logical consistency checks for project parameters."""

from __future__ import annotations

import math
from typing import List

from .project_models import Project

NUMERIC_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.5, 2000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 1.0),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.5, 2.0),
}


def check_range(field: str, value) -> float:
    """Validate a single numeric parameter and return it as float.

    Raises ValueError when the value is not finite or outside the allowed range.
    """
    lo, hi = NUMERIC_RANGES[field]
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number, got {value!r}") from exc
    if not math.isfinite(number) or number < lo or number > hi:
        raise ValueError(f"{field} must be between {lo:g} and {hi:g}, got {value}")
    return number


def validate_project(project: Project) -> List[str]:
    """Validate a project.

    Hard errors (range violations, inconsistent cost ratios) raise ValueError.
    Soft logical consistency issues are returned as a list of warning strings.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("store name must not be empty")

    for field in NUMERIC_RANGES:
        try:
            check_range(field, getattr(project, field))
        except ValueError as exc:
            errors.append(str(exc))

    categories = project.categories or {}
    for cat_name, ratio in categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"category '{cat_name}' proportion must be between 0 and 1")
    if categories:
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"category proportions sum to {total:.1%}, expected 100%"
            )
    else:
        warnings.append("no category composition provided")

    cost_ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_ratio_sum >= 1.0:
        errors.append(
            "ingredient, packaging, commission and platform fee ratios must sum to "
            "less than 100% of revenue"
        )
    elif cost_ratio_sum > 0.6:
        warnings.append(
            f"variable cost ratios sum to {cost_ratio_sum:.0%}, leaving a thin margin"
        )

    if project.ingredient_cost_ratio + project.packaging_cost_ratio > 0.6:
        warnings.append("food and packaging cost above 60% is well above industry norms")
    if project.conversion_rate > 0.6:
        warnings.append("in-store conversion rate above 60% is unusually high")
    if project.daily_customers == 0:
        warnings.append("daily exposure is zero; no orders can be forecast")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be 0")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("store coordinates are not set")

    if errors:
        raise ValueError("; ".join(errors))
    return warnings
