"""Input validation: range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Any

from .project_models import Project

FIELD_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (5.0, 500.0),
    "daily_customers": (1.0, 10000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 5_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 20_000_000.0),
}

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "residential",
    "office",
    "campus",
    "tourist",
    "transport hub",
)

# Industry benchmark ranges for critical ratio metrics.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "conversion_rate": (0.15, 0.60),
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.03, 0.20),
    "platform_fee_rate": (0.00, 0.08),
}

# Conversion used by the rough order estimate in consistency checks.
_ORDER_CONVERSION_ESTIMATE = 0.8


def as_float(value: Any, field: str) -> float:
    """Convert ``value`` to a finite float or raise ``ValueError``."""
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a number, got {value!r}") from exc
    if not math.isfinite(result):
        raise ValueError(f"{field} must be a finite number, got {value!r}")
    return result


def check_numeric_ranges(values: dict[str, Any]) -> list[str]:
    """Return error messages for numeric fields outside their allowed ranges."""
    errors: list[str] = []
    for field, (low, high) in FIELD_RANGES.items():
        if field not in values:
            continue
        try:
            value = as_float(values[field], field)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not low <= value <= high:
            errors.append(
                f"{field}={value:g} is outside the allowed range [{low:g}, {high:g}]"
            )
    return errors


def _safe_float(project: Project, field: str, default: float = 0.0) -> float:
    try:
        return float(getattr(project, field))
    except (TypeError, ValueError):
        return default


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``. Errors make the project invalid; warnings are
    logical-consistency prompts and benchmark deviations.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Store name must not be empty.")

    errors.extend(check_numeric_ranges({f: getattr(project, f) for f in FIELD_RANGES}))

    categories = project.categories or {}
    if not categories:
        errors.append("At least one category is required.")
    else:
        try:
            ratios = {str(k): float(v) for k, v in categories.items()}
        except (TypeError, ValueError):
            ratios = {}
            errors.append("Category ratios must be numbers.")
        if ratios:
            if any(v < 0 for v in ratios.values()):
                errors.append("Category ratios must not be negative.")
            total = sum(ratios.values())
            if total <= 0:
                errors.append("Category ratios must sum to a positive value.")
            elif abs(total - 1.0) > 0.01 and abs(total - 100.0) > 0.5:
                warnings.append(
                    f"Category ratios sum to {total:.2f}; they will be normalised to 100%."
                )

    if project.business_circle_type not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business circle type '{project.business_circle_type}' is not a standard type "
            f"({', '.join(BUSINESS_CIRCLE_TYPES)})."
        )

    if _safe_float(project, "longitude") == 0 and _safe_float(project, "latitude") == 0:
        warnings.append("Coordinates are not set (0, 0); exposure uses a 10% penalty.")

    variable_rate = (
        _safe_float(project, "ingredient_cost_ratio")
        + _safe_float(project, "packaging_cost_ratio")
        + _safe_float(project, "commission_rate")
        + _safe_float(project, "platform_fee_rate")
    )
    if variable_rate >= 0.8:
        warnings.append(
            f"Variable cost ratios add up to {variable_rate:.0%}, leaving very little contribution margin."
        )

    if _safe_float(project, "initial_investment") == 0:
        warnings.append("Initial investment is 0; payback period will be 0 months.")

    expected_orders = (
        _safe_float(project, "daily_customers")
        * _safe_float(project, "conversion_rate")
        * _ORDER_CONVERSION_ESTIMATE
    )
    if expected_orders < 1:
        warnings.append("Expected daily orders are below 1; check exposure and conversion rate.")

    fixed_monthly = (
        _safe_float(project, "monthly_rent")
        + _safe_float(project, "monthly_labor_cost")
        + _safe_float(project, "monthly_marketing_cost")
    )
    potential_revenue = (
        _safe_float(project, "avg_item_price") * expected_orders * 30
    )
    if potential_revenue > 0 and fixed_monthly > potential_revenue:
        warnings.append(
            "Fixed operating costs exceed the rough monthly revenue estimate; the store may not break even."
        )

    for field, (low, high) in BENCHMARKS.items():
        value = _safe_float(project, field, default=float("nan"))
        if math.isfinite(value) and not low <= value <= high:
            warnings.append(
                f"{field} = {value:.2f} is outside the industry benchmark [{low:.2f}, {high:.2f}]."
            )

    return errors, warnings
