"""Range checks, logical consistency checks and benchmark prompts."""

from __future__ import annotations

import math
import re
from typing import List, Tuple

from .benchmarks import get_benchmark
from .project_models import Project

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "cbd",
    "office",
    "mall",
    "street",
    "residential",
    "university",
    "transit",
    "scenic",
)

RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 2000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0001, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
}

_INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors make the project unusable;
    warnings are logical-consistency prompts or benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Store name must not be empty")
    elif _INVALID_NAME_CHARS.search(project.name):
        errors.append("Store name must not contain any of \\ / : * ? \" < > |")

    for field_name, (low, high) in RANGES.items():
        value = float(getattr(project, field_name))
        if not math.isfinite(value) or value < low or value > high:
            errors.append(f"{field_name} must be between {low:g} and {high:g} (got {value:g})")

    if not project.categories:
        errors.append("At least one category is required")
    else:
        for cat_name, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' proportion must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total * 100:.1f}%, expected 100%")

    if project.business_circle_type.lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Business district type is not a standard type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)})"
        )

    variable_rates = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_rates >= 1.0:
        errors.append("Variable cost rates (ingredient, packaging, commission, platform fee) must total less than 100%")
    elif variable_rates > 0.8:
        warnings.append(f"Variable cost rates total {variable_rates * 100:.1f}% of price, leaving a very thin margin")

    if project.ingredient_cost_ratio > get_benchmark("ingredient_cost_ratio") * 1.5:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio * 100:.1f}% is well above the "
            f"{get_benchmark('ingredient_cost_ratio') * 100:.0f}% industry benchmark"
        )
    if project.conversion_rate > 0.6:
        warnings.append("Order conversion rate above 60% is unusually high; please verify")
    if project.daily_customers == 0 and project.monthly_rent > 0:
        warnings.append("Zero passing customers with positive rent: the store cannot cover its costs")
    if project.avg_item_price > 0 and project.monthly_rent > 0 and project.daily_customers == 0:
        warnings.append("Daily passing customers is zero; order forecast will be zero")

    return errors, warnings
