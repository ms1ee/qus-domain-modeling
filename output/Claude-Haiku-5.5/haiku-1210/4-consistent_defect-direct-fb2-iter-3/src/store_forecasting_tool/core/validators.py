"""Input validation: range checks, logical consistency and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project

# Accepted ranges (inclusive) for numeric parameters.
PARAM_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 500.0),
    "daily_customers": (0.0, 20000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1e7),
    "monthly_labor_cost": (0.0, 1e7),
    "monthly_marketing_cost": (0.0, 1e7),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1e9),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

# Industry benchmark ranges: (low, high, description).
INDUSTRY_BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.05, "2%-5% of revenue"),
    "conversion_rate": (0.20, 0.45, "20%-45% order conversion"),
    "commission_rate": (0.03, 0.08, "3%-8% of revenue"),
    "platform_fee_rate": (0.03, 0.08, "3%-8% of revenue"),
    "subsidy_rate": (0.00, 0.10, "0%-10% of unit price"),
}

VARIABLE_COST_WARNING_RATIO = 0.80


def _is_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the input invalid; warnings are
        logical-consistency prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name or "").strip():
        errors.append("Project name must not be empty.")

    for text_field in ("city", "area", "business_circle_type"):
        if not str(getattr(project, text_field) or "").strip():
            warnings.append(f"{text_field} is empty.")

    for field, (low, high) in PARAM_RANGES.items():
        value = getattr(project, field, None)
        if not _is_number(value):
            errors.append(f"{field} must be a finite number.")
            continue
        if not low <= value <= high:
            errors.append(f"{field}={value} is outside the allowed range [{low}, {high}].")

    categories = project.categories
    if not isinstance(categories, dict) or not categories:
        errors.append("At least one category with a ratio is required.")
    else:
        numeric_total = 0.0
        for name, ratio in categories.items():
            if not _is_number(ratio) or not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{name}' ratio must be between 0 and 1.")
            else:
                numeric_total += ratio
        if abs(numeric_total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {numeric_total:.2%}; they will be normalised."
            )

    # Logical consistency checks.
    variable_ratio = sum(
        getattr(project, f, 0.0) if _is_number(getattr(project, f, None)) else 0.0
        for f in ("ingredient_cost_ratio", "packaging_cost_ratio",
                  "commission_rate", "platform_fee_rate")
    )
    if variable_ratio >= 1.0:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.2%} of revenue; "
            "the store cannot make a profit under these assumptions."
        )
    elif variable_ratio >= VARIABLE_COST_WARNING_RATIO:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.2%} of revenue, "
            "leaving a very thin contribution margin."
        )
    if _is_number(project.daily_customers) and _is_number(project.conversion_rate):
        if project.daily_customers == 0 or project.conversion_rate == 0:
            warnings.append("Zero customer flow or conversion: no orders are expected.")
    if _is_number(project.initial_investment) and project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")
    if (
        _is_number(project.subsidy_rate)
        and _is_number(project.price_elasticity)
        and project.subsidy_rate > 0
        and project.price_elasticity == 0
    ):
        warnings.append("Subsidy has no demand effect because price elasticity is 0.")

    # Industry benchmarks.
    for field, (low, high, description) in INDUSTRY_BENCHMARKS.items():
        value = getattr(project, field, None)
        if _is_number(value) and not low <= value <= high:
            warnings.append(
                f"{field} = {value:.2%} is outside the industry benchmark ({description})."
            )

    return errors, warnings
