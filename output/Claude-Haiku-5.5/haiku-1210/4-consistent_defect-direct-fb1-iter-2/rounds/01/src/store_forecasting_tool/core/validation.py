"""Range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .project_models import BUSINESS_CIRCLE_TYPES, NUMERIC_FIELDS, Project

# Allowed numeric ranges (inclusive).
RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
}

# Industry benchmark ranges (low, high).
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.03, 0.06),
    "conversion_rate": (0.25, 0.45),
    "gross_margin": (0.60, 0.70),
    "labor_ratio": (0.20, 0.30),
    "rent_ratio": (0.05, 0.15),
    "marketing_ratio": (0.02, 0.08),
    "platform_ratio": (0.00, 0.25),
    "payback_months": (0.0, 24.0),
}


def field_label(field_name: str) -> str:
    """Human-readable label for a field, with benchmark hint when available."""
    label = field_name.replace("_", " ").capitalize()
    if field_name in BENCHMARKS and field_name != "payback_months":
        low, high = BENCHMARKS[field_name]
        label += f" (benchmark {low:.0%}-{high:.0%})"
    return label


def check_field_value(field_name: str, value) -> Optional[str]:
    """Return an error message if a numeric value is out of range, else None."""
    if field_name not in RANGE_RULES:
        return None
    low, high = RANGE_RULES[field_name]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number (got {value!r})."
    if math.isnan(number) or not low <= number <= high:
        return f"{field_name} must be between {low:g} and {high:g} (got {value})."
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    for label, value in (
        ("Project name", project.name),
        ("City", project.city),
        ("Area", project.area),
        ("Business circle type", project.business_circle_type),
    ):
        if not str(value).strip():
            errors.append(f"{label} must not be empty.")

    for field_name in NUMERIC_FIELDS:
        msg = check_field_value(field_name, getattr(project, field_name))
        if msg:
            errors.append(msg)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        ratios = []
        for name, ratio in project.categories.items():
            value = float(ratio)
            ratios.append(value)
            if not 0.0 <= value <= 1.0:
                errors.append(f"Category '{name}' share must be between 0 and 1.")
        total = sum(ratios)
        if abs(total - 1.0) > 0.01:
            errors.append(
                f"Category proportions sum to {total:.3f}; they must sum to 1.00."
            )
        if ratios and max(ratios) > 0.8:
            warnings.append("One category exceeds 80% of the mix; the menu is highly concentrated.")

    if project.business_circle_type not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Business circle type is not one of the standard types: "
            + ", ".join(BUSINESS_CIRCLE_TYPES)
        )

    variable_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_total >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_total:.0%} of price, leaving almost no contribution margin."
        )
    if project.daily_customers < 50:
        warnings.append("Daily customer exposure is very low (< 50); forecasts will be unstable.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if project.monthly_rent == 0:
        warnings.append("Monthly rent is zero; please confirm this is intended.")

    for key in ("ingredient_cost_ratio", "packaging_cost_ratio", "conversion_rate"):
        value = float(getattr(project, key))
        low, high = BENCHMARKS[key]
        if not low <= value <= high:
            warnings.append(
                f"{field_label(key).split(' (')[0]} {value:.1%} is outside the benchmark range "
                f"{low:.0%}-{high:.0%}."
            )

    return errors, warnings
