"""Input validation: range checks, logical consistency and benchmarks."""

from __future__ import annotations

import math
from typing import Any

from .project_models import CATEGORY_FIELD, NUMERIC_FIELDS, STRING_FIELDS, Project


# Industry-standard benchmark ranges (low, high) for critical metrics.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.36),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.00, 0.05),
    "platform_fee_rate": (0.00, 0.18),
    "conversion_rate": (0.15, 0.45),
}

# Allowed ranges (inclusive) for numeric parameters.
RANGE_RULES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 100000.0),
    "daily_customers": (1.0, 100000.0),
    "conversion_rate": (0.001, 1.0),
    "ingredient_cost_ratio": (0.0, 0.95),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1e9),
}


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def validate_range(field_name: str, value: Any) -> str | None:
    """Return an error message if ``value`` is outside the allowed range."""
    low, high = RANGE_RULES.get(field_name, (-math.inf, math.inf))
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number"
    if not math.isfinite(number):
        return f"{field_name} must be a finite number"
    if number < low or number > high:
        return f"{field_name} = {number:g} is outside the allowed range [{low:g}, {high:g}]"
    return None


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are hard range/format
    violations; warnings are logical-consistency prompts and benchmark gaps.
    """
    errors: list[str] = []
    warnings: list[str] = []

    for field_name in STRING_FIELDS:
        if not str(getattr(project, field_name, "") or "").strip():
            errors.append(f"'{field_name}' must not be empty")

    for field_name in NUMERIC_FIELDS:
        message = validate_range(field_name, getattr(project, field_name, None))
        if message:
            errors.append(message)

    categories = getattr(project, CATEGORY_FIELD, None) or {}
    if not categories:
        errors.append("at least one category proportion is required")
    else:
        for name, ratio in categories.items():
            number = _as_float(ratio, default=-1.0)
            if number < 0.0 or number > 1.0:
                errors.append(f"category '{name}' proportion must be between 0 and 1")
        total = sum(_as_float(v, 0.0) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"category proportions sum to {total:.1%}, expected 100%"
            )

    ingredient = _as_float(project.ingredient_cost_ratio)
    packaging = _as_float(project.packaging_cost_ratio)
    commission = _as_float(project.commission_rate)
    platform = _as_float(project.platform_fee_rate)
    variable_ratio = ingredient + packaging + commission + platform
    if variable_ratio >= 0.95:
        errors.append(
            f"variable cost ratios total {variable_ratio:.0%}, leaving no contribution margin"
        )
    elif variable_ratio >= 0.75:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.0%}; margins will be very thin"
        )

    if _as_float(project.initial_investment) == 0.0:
        warnings.append("initial investment is 0; payback period will be reported as 0")

    if _as_float(project.monthly_rent) + _as_float(project.monthly_labor_cost) == 0.0:
        warnings.append("rent and labor costs are both 0; please confirm this is intended")

    for field_name, (low, high) in BENCHMARKS.items():
        value = _as_float(getattr(project, field_name, None), default=-1.0)
        if value < low or value > high:
            warnings.append(
                f"{field_name} = {value:g} is outside the industry benchmark range {low:g}-{high:g}"
            )

    return errors, warnings
