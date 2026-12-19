"""Parameter range checks, logical consistency prompts and industry benchmarks."""
from __future__ import annotations

import math
import re

from .project_models import Project

INVALID_NAME_PATTERN = re.compile(r'[\\/:*?"<>|]')

NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 10_000_000_000.0),
    "platform_subsidy_rate": (0.0, 0.9),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.0, 3.0),
}

# Industry benchmark ranges (low, high, label) for ratio metrics.
BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "conversion_rate": (0.20, 0.40, "in-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging cost ratio"),
    "commission_rate": (0.15, 0.20, "platform commission rate"),
    "platform_fee_rate": (0.00, 0.06, "platform fee rate"),
    "platform_subsidy_rate": (0.03, 0.10, "platform subsidy rate"),
}

# Benchmarks for ratios derived from estimated monthly revenue.
DERIVED_BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "labor_ratio": (0.20, 0.30, "labor cost to revenue"),
    "rent_ratio": (0.06, 0.12, "rent to revenue"),
    "marketing_ratio": (0.02, 0.05, "marketing cost to revenue"),
}


def is_valid_name(name: str) -> bool:
    """Project names are used as file names, so forbid path-like characters."""
    if not name or not name.strip():
        return False
    if len(name) > 60:
        return False
    return INVALID_NAME_PATTERN.search(name) is None


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project."""
    errors: list[str] = []
    warnings: list[str] = []

    if not is_valid_name(project.name):
        errors.append("Project name is empty, too long or contains forbidden characters (\\ / : * ? \" < > |).")

    for attr, (low, high) in NUMERIC_RANGES.items():
        value = getattr(project, attr)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or math.isnan(value):
            errors.append(f"{attr} must be a number.")
            continue
        if not (low <= value <= high):
            errors.append(f"{attr}={value} is outside the allowed range [{low}, {high}].")

    if not project.city:
        warnings.append("City is not set.")
    if not project.business_circle_type:
        warnings.append("Business district type is not set; a default exposure factor (1.0) will be used.")

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for cat, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{cat}' ratio {ratio} must be within [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions sum to {total:.3f}; they must sum to 1.0.")

    # Logical consistency prompts
    variable_ratio_sum = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    if variable_ratio_sum >= 0.9:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio_sum:.0%} of revenue; little margin remains."
        )
    if project.initial_investment > 0 and project.daily_customers == 0:
        warnings.append("Initial investment is set but daily customers is 0; the store will never pay back.")

    # Benchmark checks on direct ratios
    for attr, (low, high, label) in BENCHMARKS.items():
        value = getattr(project, attr, None)
        if isinstance(value, (int, float)) and not (low <= value <= high):
            warnings.append(
                f"Benchmark: {label} is {value:.1%}; typical range is {low:.0%}-{high:.0%}."
            )

    # Benchmark checks on revenue-derived ratios (rough estimate)
    est_monthly_revenue = (
        project.avg_item_price * project.daily_customers * project.conversion_rate * 30
    )
    if est_monthly_revenue > 0:
        derived = {
            "labor_ratio": project.monthly_labor_cost / est_monthly_revenue,
            "rent_ratio": project.monthly_rent / est_monthly_revenue,
            "marketing_ratio": project.monthly_marketing_cost / est_monthly_revenue,
        }
        for key, (low, high, label) in DERIVED_BENCHMARKS.items():
            value = derived[key]
            if not (low <= value <= high):
                warnings.append(
                    f"Benchmark: {label} is about {value:.1%}; typical range is {low:.0%}-{high:.0%}."
                )

    return errors, warnings
