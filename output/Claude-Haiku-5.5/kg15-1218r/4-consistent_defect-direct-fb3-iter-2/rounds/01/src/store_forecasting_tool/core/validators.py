"""Input validation: range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Mapping, Tuple

# Allowed numeric ranges for project parameters (inclusive).
RANGE_LIMITS: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (1.0, 20000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 5_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
}

# Industry-standard benchmark bands (low, high) for critical metrics.
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "gross_profit_margin": (0.55, 0.75),
    "ingredient_cost_ratio": (0.20, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.00, 0.15),
    "platform_fee_rate": (0.00, 0.08),
    "conversion_rate": (0.20, 0.50),
    "rent_to_revenue": (0.00, 0.12),
    "labor_to_revenue": (0.15, 0.30),
    "payback_period_months": (0.0, 24.0),
}

# Reference three-level category mix (main / side / beverage).
CATEGORY_BENCHMARK_MIX: Dict[str, float] = {"main": 0.50, "side": 0.25, "beverage": 0.25}

CATEGORY_SUM_TOLERANCE = 0.01


def check_ranges(values: Mapping[str, float]) -> List[str]:
    """Return a list of human-readable range errors (empty list when valid)."""
    errors: List[str] = []
    for field_name, value in values.items():
        if field_name not in RANGE_LIMITS:
            continue
        low, high = RANGE_LIMITS[field_name]
        if not math.isfinite(value):
            errors.append(f"{field_name} must be a finite number")
        elif not (low <= value <= high):
            errors.append(f"{field_name} = {value} is outside the allowed range [{low}, {high}]")
    return errors


def normalize_categories(categories: Mapping[str, float]) -> Dict[str, float]:
    """Validate category ratios and normalise them so they sum to exactly 1.

    Ratios may be given as fractions (summing to 1) or percentages (summing to 100).
    """
    if not categories:
        raise ValueError("at least one category is required")
    cleaned: Dict[str, float] = {}
    for name, ratio in categories.items():
        key = str(name).strip().lower()
        if not key:
            raise ValueError("category names cannot be empty")
        try:
            value = float(ratio)
        except (TypeError, ValueError):
            raise ValueError(f"ratio of category '{key}' must be a number") from None
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"ratio of category '{key}' must be a non-negative number")
        cleaned[key] = cleaned.get(key, 0.0) + value
    total = sum(cleaned.values())
    if (abs(total - 1.0) > CATEGORY_SUM_TOLERANCE
            and abs(total - 100.0) > CATEGORY_SUM_TOLERANCE * 100):
        raise ValueError(f"category ratios must sum to 1 (got {total:.4f})")
    return {key: value / total for key, value in cleaned.items()}


def consistency_warnings(project) -> List[str]:
    """Logical consistency prompts for a project (duck-typed on Project attributes)."""
    warnings: List[str] = []
    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    if variable_ratio >= 0.9:
        warnings.append(f"Variable cost ratios add up to {variable_ratio:.0%} of the price, "
                        "leaving almost no contribution margin.")
    if project.commission_rate + project.platform_fee_rate > 0.3:
        warnings.append("Commission plus platform fee exceeds 30% of revenue; please confirm.")
    if project.conversion_rate > 0.6:
        warnings.append("Order conversion rate above 60% is unusually high for chain restaurants.")
    if project.categories and max(project.categories.values()) > 0.9:
        warnings.append("One category accounts for over 90% of the sales mix; check the category structure.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be reported as 0 months.")
    if project.monthly_rent == 0 and project.monthly_labor_cost == 0:
        warnings.append("Monthly rent and labor cost are both zero; please confirm.")
    if project.subsidy_rate > 0.2:
        warnings.append("A platform subsidy rate above 20% will heavily reduce the customer unit price.")
    if not project.city or not project.area:
        warnings.append("City or region is empty; geographic analysis will be less accurate.")
    if abs(project.longitude) < 1e-6 and abs(project.latitude) < 1e-6:
        warnings.append("Coordinates are (0, 0); please confirm the store location.")
    return warnings


def benchmark_comparison(metrics: Mapping[str, float]) -> List[str]:
    """Compare metrics with industry benchmark bands and return readable lines."""
    lines: List[str] = []
    for key, (low, high) in BENCHMARKS.items():
        if key not in metrics:
            continue
        value = float(metrics[key])
        if low <= value <= high:
            status = "within benchmark"
        elif value < low:
            status = "below benchmark"
        else:
            status = "above benchmark"
        lines.append(f"{key}: {value:.2f} (benchmark {low:g}-{high:g}) -> {status}")
    return lines
