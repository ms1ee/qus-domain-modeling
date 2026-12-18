"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..core.project_models import Project

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "school",
    "tourist",
    "transport hub",
    "community",
)

RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100000000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
}

# field -> (benchmark low, benchmark high, description)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.20, 0.40, "in-store conversion, industry typical 20%-40%"),
    "ingredient_cost_ratio": (0.28, 0.36, "ingredient cost, industry typical 28%-36% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost, industry typical 2%-6% of revenue"),
    "commission_rate": (0.00, 0.15, "commission, typical up to 15%"),
    "platform_fee_rate": (0.03, 0.18, "platform fee, typical 3%-18%"),
    "subsidy_rate": (0.00, 0.10, "platform subsidy, typical 0%-10%"),
    "price_elasticity": (1.0, 2.0, "price elasticity, typical 1.0-2.0"),
}

CATEGORY_SUM_TOLERANCE = 0.01


def check_range(field_name: str, value: float) -> Optional[str]:
    """Return an error message if the value is outside its allowed range, else None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number"
    if not math.isfinite(number):
        return f"{field_name} must be a finite number"
    low, high = RANGES.get(field_name, (-math.inf, math.inf))
    if number < low or number > high:
        return f"{field_name} must be between {low:g} and {high:g} (got {number:g})"
    return None


def benchmark_warnings(project: Project) -> List[str]:
    """Return warnings for values outside industry benchmark ranges."""
    warnings: List[str] = []
    for field_name, (low, high, text) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{field_name} = {value:g} is outside the benchmark ({text})"
            )
    return warnings


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty")

    for field_name in RANGES:
        message = check_range(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category ratio is required")
    else:
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            errors.append(f"Category ratios must sum to 1.0 (current sum {total:.3f})")
        for name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{name}' ratio must be between 0 and 1")

    if project.business_circle_type.lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Business district type is not a standard type: "
            + ", ".join(BUSINESS_CIRCLE_TYPES)
        )

    total_cost_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if total_cost_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient + packaging + commission + platform fee) "
            "must be below 100% of revenue"
        )
    elif total_cost_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {total_cost_ratio:.0%} of revenue; margins will be very thin"
        )

    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is 0 while daily customers are positive; no orders will be forecast")
    if project.daily_customers == 0:
        warnings.append("Daily customer traffic is 0; no orders will be forecast")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be 0 months")
    if project.subsidy_rate >= 0.3:
        warnings.append("Platform subsidy rate is very high; unit price erosion may dominate")

    warnings.extend(benchmark_warnings(project))
    return errors, warnings
