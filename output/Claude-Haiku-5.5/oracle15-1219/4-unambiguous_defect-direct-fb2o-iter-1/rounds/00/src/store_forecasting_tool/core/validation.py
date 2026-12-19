"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .project_models import Project

# field -> (min, max) accepted range
RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 1.5),
}

# field -> (benchmark low, benchmark high, note)
BENCHMARKS = {
    "avg_item_price": (20.0, 80.0, "typical casual dining ticket size"),
    "conversion_rate": (0.20, 0.45, "typical order conversion of store visitors"),
    "ingredient_cost_ratio": (0.28, 0.35, "industry food cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "industry packaging cost ratio"),
    "commission_rate": (0.05, 0.20, "typical delivery commission"),
    "platform_fee_rate": (0.00, 0.06, "typical platform service fee"),
    "platform_subsidy_rate": (0.00, 0.10, "typical platform subsidy level"),
    "price_elasticity": (1.0, 2.0, "typical food service price elasticity"),
}


def check_range(field_name: str, value) -> Optional[str]:
    """Return an error message if value is outside the accepted range, else None."""
    low, high = RANGE_RULES[field_name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number."
    if math.isnan(number) or not (low <= number <= high):
        return f"{field_name} = {value} is outside the allowed range [{low:g}, {high:g}]."
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name in RANGE_RULES:
        message = check_range(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    categories = project.categories or {}
    if not categories:
        warnings.append("No category composition provided.")
    else:
        if any(float(v) < 0 for v in categories.values()):
            errors.append("Category ratios must be non-negative.")
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.2f}; expected 1.00.")

    try:
        cost_load = (
            float(project.ingredient_cost_ratio)
            + float(project.packaging_cost_ratio)
            + float(project.commission_rate)
            + float(project.platform_fee_rate)
        )
        if cost_load >= 1.0:
            errors.append(
                f"Variable cost ratios total {cost_load:.0%}, which leaves no contribution margin."
            )
        elif cost_load > 0.8:
            warnings.append(
                f"Variable cost ratios total {cost_load:.0%}; contribution margin is very thin."
            )
    except (TypeError, ValueError):
        pass

    if float(project.daily_customers) > 0 and float(project.conversion_rate) == 0:
        warnings.append("Daily customers are positive but conversion rate is zero.")

    fixed_costs = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
    )
    if float(project.initial_investment) > 0 and fixed_costs == 0:
        warnings.append("Initial investment is set but no monthly fixed costs are entered.")

    for field_name, (low, high, note) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low:
            warnings.append(
                f"{field_name} = {value:g} is below the benchmark {low:g}-{high:g} ({note})."
            )
        elif value > high:
            warnings.append(
                f"{field_name} = {value:g} is above the benchmark {low:g}-{high:g} ({note})."
            )

    return errors, warnings
