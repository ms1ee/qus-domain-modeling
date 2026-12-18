"""Input validation: range checks, logical consistency and industry benchmarks."""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .project_models import Project, normalize_categories

VALID_CIRCLE_TYPES: Tuple[str, ...] = (
    "office",
    "residential",
    "university",
    "tourist",
    "mall",
    "street",
    "transport_hub",
    "community",
)

NUMERIC_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.5, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 5000000.0),
    "monthly_labor_cost": (0.0, 5000000.0),
    "monthly_marketing_cost": (0.0, 2000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 50000000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

# (lower bound, upper bound, description) for critical ratio metrics.
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "ingredient cost / revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost / revenue"),
    "commission_rate": (0.03, 0.10, "delivery commission rate"),
    "platform_fee_rate": (0.00, 0.06, "platform service fee rate"),
    "conversion_rate": (0.20, 0.45, "order conversion rate"),
}


def _in_range(value: float, bounds: Tuple[float, float]) -> bool:
    return math.isfinite(value) and bounds[0] <= value <= bounds[1]


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors make the project unusable;
    warnings are logical-consistency or benchmark prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, bounds in NUMERIC_RANGES.items():
        value = getattr(project, field_name, None)
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors.append(f"{field_name} must be a number.")
            continue
        if not _in_range(number, bounds):
            errors.append(
                f"{field_name} = {number} is outside the allowed range "
                f"[{bounds[0]}, {bounds[1]}]."
            )

    raw_categories = project.categories or {}
    if not raw_categories:
        warnings.append("No category composition given; a single main category is assumed.")
    else:
        total = sum(float(v) for v in raw_categories.values() if _is_number(v))
        if any(_is_number(v) and float(v) < 0 for v in raw_categories.values()):
            errors.append("Category ratios must not be negative.")
        if total > 0 and abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}, not 1.00; they will be normalized."
            )

    if project.business_circle_type not in VALID_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not one of "
            f"{', '.join(VALID_CIRCLE_TYPES)}; a neutral location factor (1.0) is used."
        )

    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are not set (longitude and latitude are both 0).")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.85:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of revenue; "
            "the store is unlikely to be profitable."
        )
    if project.commission_rate > 0 and project.platform_fee_rate > 0 and (
        project.commission_rate + project.platform_fee_rate > 0.20
    ):
        warnings.append(
            "Commission and platform fee are both high; check for double counting."
        )
    if project.platform_subsidy_rate >= 0.30:
        warnings.append("Platform subsidy rate above 30% is unusually high.")
    if project.daily_customers <= 0:
        warnings.append("Daily customer traffic is zero; no orders can be forecast.")
    if project.initial_investment <= 0:
        warnings.append("Initial investment is zero; payback period will be 0.")

    for field_name, (low, high, description) in BENCHMARKS.items():
        value = float(getattr(project, field_name, 0.0))
        if math.isfinite(value) and not (low <= value <= high):
            warnings.append(
                f"Benchmark check: {description} is {value:.1%}, "
                f"industry range is {low:.0%}-{high:.0%}."
            )

    normalize_categories(raw_categories)  # ensures normalization never fails
    return errors, warnings


def _is_number(value: object) -> bool:
    try:
        float(value)  # type: ignore[arg-type]
        return True
    except (TypeError, ValueError):
        return False
