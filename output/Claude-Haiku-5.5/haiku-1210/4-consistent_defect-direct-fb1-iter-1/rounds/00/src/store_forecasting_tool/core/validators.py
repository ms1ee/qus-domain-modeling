"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

BUSINESS_CIRCLE_TYPES = (
    "CBD",
    "office",
    "transport hub",
    "campus",
    "tourist",
    "mixed",
    "residential",
)

# Allowed ranges [low, high] for numeric fields.
RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (1.0, 20000.0),
    "conversion_rate": (0.01, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

# Industry benchmark ranges: field -> (low, high, description).
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.35, "industry typical 28%-35% of item price"),
    "packaging_cost_ratio": (0.03, 0.06, "industry typical 3%-6% of item price"),
    "commission_rate": (0.05, 0.20, "delivery platform commission typically 5%-20%"),
    "platform_fee_rate": (0.00, 0.06, "typical platform service fee 0%-6%"),
    "conversion_rate": (0.20, 0.50, "typical in-store conversion 20%-50%"),
    "subsidy_rate": (0.00, 0.10, "typical platform subsidy 0%-10%"),
    "price_elasticity": (1.0, 2.0, "typical price elasticity 1.0-2.0"),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
CATEGORY_TOLERANCE = 0.02
VARIABLE_RATIO_LIMIT = 0.85


def check_range(field_name: str, value) -> str | None:
    """Return an error message when ``value`` is outside the allowed range."""
    lo, hi = RANGES[field_name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number"
    if math.isnan(number) or not (lo <= number <= hi):
        return f"{field_name} = {value} is outside the allowed range [{lo}, {hi}]"
    return None


def validate_categories(categories: Dict[str, float]) -> List[str]:
    """Validate the three-level category proportions."""
    errors: List[str] = []
    if not categories:
        return ["at least one product category is required"]
    total = 0.0
    for name, ratio in categories.items():
        if not str(name).strip():
            errors.append("category names must not be empty")
            continue
        try:
            value = float(ratio)
        except (TypeError, ValueError):
            errors.append(f"category '{name}' proportion must be a number")
            continue
        if not (0.0 <= value <= 1.0):
            errors.append(f"category '{name}' proportion {value} must be between 0 and 1")
        total += value
    if abs(total - 1.0) > CATEGORY_TOLERANCE:
        errors.append(f"category proportions sum to {total:.2f}, expected 1.00")
    return errors


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project unusable; warnings are
        consistency prompts and benchmark comparisons.
    """
    errors: List[str] = []
    warnings: List[str] = []

    for field in TEXT_FIELDS:
        if not str(getattr(project, field, "")).strip():
            errors.append(f"{field} must not be empty")

    for field in RANGES:
        message = check_range(field, getattr(project, field))
        if message:
            errors.append(message)

    errors.extend(validate_categories(project.categories))

    for field, (low, high, description) in BENCHMARKS.items():
        try:
            value = float(getattr(project, field))
        except (TypeError, ValueError):
            continue
        if not (low <= value <= high):
            warnings.append(
                f"{field} = {value:.4g} is outside the benchmark range {low}-{high} ({description})"
            )

    try:
        variable_ratio = (
            float(project.ingredient_cost_ratio)
            + float(project.packaging_cost_ratio)
            + float(project.commission_rate)
            + float(project.platform_fee_rate)
        )
        if variable_ratio >= VARIABLE_RATIO_LIMIT:
            warnings.append(
                f"variable cost ratios add up to {variable_ratio:.0%} of price; "
                "little contribution is left to cover fixed costs"
            )
        fixed_total = (
            float(project.monthly_rent)
            + float(project.monthly_labor_cost)
            + float(project.monthly_marketing_cost)
        )
        if fixed_total == 0:
            warnings.append("no fixed operating costs entered; profit will be overstated")
        if float(project.initial_investment) == 0:
            warnings.append("initial investment is zero; payback period will be 0")
        if float(project.subsidy_rate) > 0 and float(project.price_elasticity) == 0:
            warnings.append("subsidy is set but price elasticity is 0; subsidy has no volume effect")
        if float(project.daily_customers) < 100:
            warnings.append("daily customer flow is very low (<100); forecast reliability is limited")
    except (TypeError, ValueError):
        pass

    known = {t.lower() for t in BUSINESS_CIRCLE_TYPES}
    if str(project.business_circle_type).strip().lower() not in known:
        warnings.append(
            f"business circle type '{project.business_circle_type}' is not a standard type "
            f"({', '.join(BUSINESS_CIRCLE_TYPES)}); a default location factor will be used"
        )

    return errors, warnings
