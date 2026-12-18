"""Input validation: range checks, logical consistency and benchmark prompts."""
from __future__ import annotations

from typing import Any

from .constants import BENCHMARKS, BUSINESS_CIRCLE_TYPES

DAYS_PER_MONTH = 30

PARAMETER_RANGES: dict[str, tuple[float, float]] = {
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
    "initial_investment": (0.0, 1_000_000_000.0),
}


def check_parameter_range(name: str, value: Any) -> str | None:
    """Return an error message if the value is outside its allowed range, else None."""
    if name not in PARAMETER_RANGES:
        return None
    lo, hi = PARAMETER_RANGES[name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{name} must be a number."
    if not lo <= number <= hi:
        return f"{name} must be between {lo:g} and {hi:g} (got {number:g})."
    return None


def validate_project(project: Any) -> dict[str, list[str]]:
    """Validate a Project. Returns {"errors": [...], "warnings": [...]}."""
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field in PARAMETER_RANGES:
        message = check_parameter_range(field, getattr(project, field))
        if message:
            errors.append(message)

    circle = str(project.business_circle_type).strip().lower()
    if circle not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Unknown business district type '{project.business_circle_type}'; "
            f"expected one of: {', '.join(BUSINESS_CIRCLE_TYPES)}. Default factor 1.0 will be used."
        )

    _check_categories(project.categories, errors, warnings)
    _check_consistency(project, errors, warnings)
    _check_benchmarks(project, warnings)
    return {"errors": errors, "warnings": warnings}


def _check_categories(categories: dict, errors: list[str], warnings: list[str]) -> None:
    if not categories:
        errors.append("At least one product category is required.")
        return
    for name, ratio in categories.items():
        if not 0.0 <= float(ratio) <= 1.0:
            errors.append(f"Category '{name}' ratio must be between 0 and 1.")
    total = sum(float(v) for v in categories.values())
    if abs(total - 1.0) > 0.05:
        warnings.append(
            f"Category ratios sum to {total:.2f}; they should sum to 1.00 "
            "(normalize before forecasting)."
        )


def _check_consistency(project: Any, errors: list[str], warnings: list[str]) -> None:
    cost_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient + packaging + commission + platform fee) "
            "must total less than 100% of price."
        )
    elif cost_ratio > 0.8:
        warnings.append(
            f"Variable cost ratios total {cost_ratio:.0%} of price; little room is left for profit."
        )
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily customers is 0; no orders will be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be reported as 0.")


def _check_benchmarks(project: Any, warnings: list[str]) -> None:
    revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    if revenue <= 0:
        return
    food = (project.ingredient_cost_ratio + project.packaging_cost_ratio)
    if food > BENCHMARKS["food_cost_ratio"]:
        warnings.append(
            f"Food cost ratio {food:.0%} exceeds the industry benchmark of "
            f"{BENCHMARKS['food_cost_ratio']:.0%}."
        )
    labor = project.monthly_labor_cost / revenue
    if labor > BENCHMARKS["labor_cost_ratio"]:
        warnings.append(
            f"Estimated labor cost ratio {labor:.0%} exceeds the benchmark of "
            f"{BENCHMARKS['labor_cost_ratio']:.0%}."
        )
    rent = project.monthly_rent / revenue
    if rent > BENCHMARKS["rent_cost_ratio"]:
        warnings.append(
            f"Estimated rent ratio {rent:.0%} exceeds the benchmark of "
            f"{BENCHMARKS['rent_cost_ratio']:.0%}."
        )
