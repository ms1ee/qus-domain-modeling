"""Range checks (hard errors) and logical consistency checks (warnings)."""

from __future__ import annotations

import math

from ..config import BUSINESS_CIRCLE_FACTORS
from .benchmarks import benchmark_warnings

# Characters that cannot appear in a file name (the project name is used as a file name).
INVALID_FILENAME_CHARS = frozenset('\\/:*?"<>|')

NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1_000_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity_coefficient": (0.0, 10.0),
    "category_influence_factor": (0.0, 5.0),
}


def _is_finite_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def validate_ranges(project) -> list[str]:
    """Return hard-error messages for values outside their allowed ranges."""
    errors: list[str] = []

    name = getattr(project, "name", "")
    if not isinstance(name, str) or not name.strip():
        errors.append("Store name must not be empty.")
    elif any(char in INVALID_FILENAME_CHARS for char in name):
        errors.append(
            "Store name must not contain any of these characters: \\ / : * ? \" < > | "
            "(it is used as a file name)."
        )

    for attr, (low, high) in NUMERIC_RANGES.items():
        value = getattr(project, attr, None)
        if not _is_finite_number(value):
            errors.append(f"{attr} must be a finite number.")
        elif not low <= value <= high:
            errors.append(f"{attr} = {value:g} is outside the allowed range [{low:g}, {high:g}].")

    categories = getattr(project, "categories", None)
    if not isinstance(categories, dict) or not categories:
        errors.append("At least one category with a proportion is required.")
    else:
        for category, ratio in categories.items():
            if not _is_finite_number(ratio) or not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{category}' proportion must be between 0 and 1.")
    return errors


def validate_consistency(project) -> list[str]:
    """Return logical-consistency warnings and benchmark comparisons for the inputs."""
    warnings: list[str] = []

    total = sum(project.categories.values())
    if abs(total - 1.0) > 0.01:
        warnings.append(f"Category proportions sum to {total:.1%}; they should add up to 100%.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            f"Variable cost ratios (ingredients, packaging, commission, platform fee) total "
            f"{variable_ratio:.1%}, which leaves no contribution margin."
        )

    if project.business_circle_type.lower() not in BUSINESS_CIRCLE_FACTORS:
        warnings.append(
            f"Unrecognised business district type '{project.business_circle_type}'; a neutral "
            f"location factor of 1.0 will be used. Known types: "
            f"{', '.join(sorted(BUSINESS_CIRCLE_FACTORS))}."
        )

    if project.daily_customers == 0:
        warnings.append("Daily passing customers is zero; no orders can be forecast.")

    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be reported as 0.")

    warnings.extend(
        benchmark_warnings(
            {
                "ingredient_cost_ratio": project.ingredient_cost_ratio,
                "packaging_cost_ratio": project.packaging_cost_ratio,
                "conversion_rate": project.conversion_rate,
                "commission_rate": project.commission_rate,
                "platform_fee_rate": project.platform_fee_rate,
            }
        )
    )
    return warnings
