"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .project_models import Project

# Allowed numeric ranges (inclusive). Ratios are fractions.
NUMERIC_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.3),
    "initial_investment": (0.0, 100_000_000.0),
}

# Industry benchmark ranges for critical metrics: (low, high, description).
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "food cost is typically 28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging is typically 2%-6% of revenue"),
    "commission_rate": (0.10, 0.20, "dine-in/delivery commissions are typically 10%-20%"),
    "platform_fee_rate": (0.00, 0.06, "platform service fees are typically 0%-6%"),
    "conversion_rate": (0.30, 0.80, "visitor-to-order conversion is typically 30%-80%"),
}


def check_range(field_name: str, value: Optional[float]) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    if field_name not in NUMERIC_RANGES:
        return None
    lo, hi = NUMERIC_RANGES[field_name]
    if value is None or not isinstance(value, (int, float)) or not math.isfinite(value):
        return f"{field_name} must be a finite number"
    if not lo <= value <= hi:
        return f"{field_name} = {value} is outside the allowed range [{lo}, {hi}]"
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors are range violations; warnings are logical
        consistency prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name or not project.name.strip():
        errors.append("name must not be empty")

    for field_name in NUMERIC_RANGES:
        value = getattr(project, field_name)
        problem = check_range(field_name, value)
        if problem:
            errors.append(problem)

    if not project.categories:
        warnings.append("no category composition provided; category match uses default value")
    else:
        for cat, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"category '{cat}' ratio {ratio} must be within [0, 1]")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"category ratios sum to {total:.2f}, expected 1.00")

    if project.ingredient_cost_ratio + project.packaging_cost_ratio >= 0.7:
        warnings.append("ingredient + packaging cost ratios leave very little gross margin")
    if project.commission_rate + project.platform_fee_rate >= 0.3:
        warnings.append("combined channel commission and platform fees are unusually high")
    if project.initial_investment <= 0:
        warnings.append("initial investment is zero; payback period will be reported as 0")
    elif project.monthly_rent * 12 > project.initial_investment:
        warnings.append("initial investment is less than one year of rent; check consistency")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("conversion rate is zero, so no orders will be forecast")

    for field_name, (lo, hi, desc) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if not lo <= value <= hi:
            warnings.append(
                f"{field_name} {value:.1%} is outside the benchmark {lo:.0%}-{hi:.0%} ({desc})"
            )

    return errors, warnings
