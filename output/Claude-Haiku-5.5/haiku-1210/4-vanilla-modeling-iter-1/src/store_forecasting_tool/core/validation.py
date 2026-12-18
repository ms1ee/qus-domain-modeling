"""Input validation: range checks, logical consistency and benchmark prompts."""

from __future__ import annotations

import math
from typing import List, Optional

from .benchmarks import compare_with_benchmark, describe_benchmark
from .project_models import Project

RANGE_RULES = (
    ("longitude", -180.0, 180.0),
    ("latitude", -90.0, 90.0),
    ("avg_item_price", 1.0, 1000.0),
    ("daily_customers", 0.0, 100000.0),
    ("conversion_rate", 0.0, 1.0),
    ("ingredient_cost_ratio", 0.0, 1.0),
    ("packaging_cost_ratio", 0.0, 1.0),
    ("commission_rate", 0.0, 1.0),
    ("platform_fee_rate", 0.0, 1.0),
    ("monthly_rent", 0.0, 10_000_000.0),
    ("monthly_labor_cost", 0.0, 10_000_000.0),
    ("monthly_marketing_cost", 0.0, 10_000_000.0),
    ("initial_investment", 0.0, 100_000_000.0),
    ("subsidy_rate", 0.0, 0.5),
    ("price_elasticity", 0.0, 5.0),
    ("category_influence_factor", 0.1, 3.0),
    ("equipment_cost", 0.0, 100_000_000.0),
    ("depreciation_period_months", 1.0, 120.0),
)

BENCHMARK_INPUTS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def validate_range(label: str, value: float, low: float, high: float) -> float:
    """Raise ValueError if value is not a finite number inside [low, high]."""
    if value is None or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number")
    if not (low <= float(value) <= high):
        raise ValueError(f"{label} must be between {low:g} and {high:g}, got {value:g}")
    return float(value)


def _range_error(attr: str, value: float, low: float, high: float) -> Optional[str]:
    try:
        validate_range(attr, value, low, high)
        return None
    except ValueError as exc:
        return str(exc)


def validate_project(project: Project) -> List[str]:
    """Validate a project.

    Returns a list of warnings (logical consistency prompts and benchmark
    comparisons). Raises ValueError listing all hard errors if any exist.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("store name must not be empty")

    for attr, low, high in RANGE_RULES:
        error = _range_error(attr, float(getattr(project, attr)), low, high)
        if error:
            errors.append(error)

    if not project.categories:
        errors.append("at least one category is required")
    else:
        for cat_name, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"category '{cat_name}' proportion must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"category proportions sum to {total:.2f}; they are normalised in the forecast"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.95:
        errors.append(
            f"variable cost ratios total {variable_ratio:.0%}, leaving no contribution margin"
        )
    elif variable_ratio >= 0.80:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.0%}; contribution margin is very thin"
        )

    if project.daily_customers == 0:
        warnings.append("daily customer flow is zero; no orders can be forecast")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0")
    if project.subsidy_rate > 0.2:
        warnings.append("platform subsidy rate above 20% is unusually high")
    if project.conversion_rate > 0.6 and len(project.categories) <= 1:
        warnings.append(
            "high conversion rate with a single category is inconsistent with typical menus"
        )
    if not project.city or not project.area:
        warnings.append("city or area is empty; geographic analysis will be generic")

    for attr in BENCHMARK_INPUTS:
        value = float(getattr(project, attr))
        status = compare_with_benchmark(attr, value)
        if status != "within range" and status != "no benchmark":
            warnings.append(
                f"{attr} = {value:.2%} is {status} ({describe_benchmark(attr)})"
            )

    if errors:
        raise ValueError("; ".join(errors))
    return warnings
