"""Range checks, logical consistency prompts and industry benchmarks."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..analysis.prediction_engine import LOCATION_FACTORS
from ..core.project_models import Project

RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 200000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 5000000.0),
    "monthly_labor_cost": (0.0, 5000000.0),
    "monthly_marketing_cost": (0.0, 5000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 50000000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.0, 3.0),
}

# (low, high, label) industry benchmark ranges for critical metrics
INDUSTRY_BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost ratio"),
    "conversion_rate": (0.10, 0.35, "in-store conversion rate"),
    "commission_rate": (0.00, 0.18, "delivery commission rate"),
    "platform_fee_rate": (0.00, 0.06, "platform fee rate"),
}


def check_field_range(name: str, value: float) -> Optional[str]:
    """Return an error message if ``value`` is out of range, otherwise None."""
    if name not in RANGES:
        return None
    low, high = RANGES[name]
    if value is None or math.isnan(value) or value < low or value > high:
        return f"{name} must be between {low:g} and {high:g} (got {value})"
    return None


def validate_project(project: Project) -> List[str]:
    """Return a list of blocking validation errors (empty when valid)."""
    errors: List[str] = []
    if not project.name:
        errors.append("Project name must not be empty.")
    if not project.city:
        errors.append("City must not be empty.")
    for name in RANGES:
        message = check_field_range(name, float(getattr(project, name)))
        if message:
            errors.append(message)
    if not project.categories:
        errors.append("At least one category ratio is required.")
    for cat, ratio in project.categories.items():
        if ratio < 0:
            errors.append(f"Category '{cat}' has a negative ratio.")
    return errors


def consistency_warnings(project: Project) -> List[str]:
    """Return logical consistency prompts (non-blocking)."""
    warnings: List[str] = []
    total = sum(project.categories.values())
    if project.categories and abs(total - 1.0) > 0.01:
        warnings.append(
            f"Category ratios sum to {total:.2f}; they will be normalised to 1 in calculations."
        )
    variable_share = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_share >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_share:.0%} of price; "
            "the store has very little contribution margin."
        )
    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")
    if project.conversion_rate > 0.5:
        warnings.append("In-store conversion rate above 50% is unusually high.")
    if project.business_circle_type.strip().lower() not in LOCATION_FACTORS:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type; "
            "a neutral location factor (1.0) is used."
        )
    if project.initial_investment <= 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")
    return warnings


def benchmark_notes(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    notes: List[str] = []
    for name, (low, high, label) in INDUSTRY_BENCHMARKS.items():
        value = float(getattr(project, name))
        if value < low:
            status = "below"
        elif value > high:
            status = "above"
        else:
            status = "within"
        notes.append(
            f"{label.capitalize()} is {value:.1%}, {status} the industry benchmark "
            f"of {low:.0%}-{high:.0%}."
        )
    return notes
