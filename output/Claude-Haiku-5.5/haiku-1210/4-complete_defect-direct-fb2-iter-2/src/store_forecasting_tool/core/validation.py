"""Range checks, logical consistency prompts and industry benchmark comparisons."""
from __future__ import annotations

import math
from typing import List, Tuple

from .project_models import Project

# Hard limits: values outside these ranges are errors.
RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1_000_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 2.0),
    "depreciation_years": (1.0, 15.0),
}

# Industry benchmarks: values outside these ranges produce warnings.
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost is typically 28%-35% of revenue"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging is typically 3%-6% of revenue"),
    "commission_rate": (0.05, 0.20, "platform commission is typically 5%-20%"),
    "platform_fee_rate": (0.02, 0.06, "platform service fee is typically 2%-6%"),
    "conversion_rate": (0.25, 0.60, "in-store conversion is typically 25%-60%"),
    "price_elasticity": (1.0, 2.0, "food delivery price elasticity is typically 1.0-2.0"),
    "depreciation_years": (3.0, 8.0, "equipment depreciation is typically 3-8 years"),
}

CATEGORY_SUM_TOLERANCE = 0.01
VARIABLE_COST_WARNING_LEVEL = 0.90
SUBSIDY_WARNING_LEVEL = 0.20
DAYS_PER_MONTH = 30


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = getattr(project, field_name)
        if not math.isfinite(value):
            errors.append(f"{field_name} must be a finite number.")
        elif not (low <= value <= high):
            errors.append(f"{field_name}={value:g} is outside the allowed range [{low:g}, {high:g}].")

    if not project.categories:
        errors.append("At least one menu category is required.")
    else:
        for cat_name, ratio in project.categories.items():
            if not math.isfinite(ratio) or ratio < 0:
                errors.append(f"Category '{cat_name}' has an invalid ratio {ratio}.")
        total = sum(v for v in project.categories.values() if math.isfinite(v))
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"Category ratios sum to {total:.3f}; they will be normalized to 1 in the model."
            )

    for field_name, (low, high, description) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if math.isfinite(value) and not (low <= value <= high):
            warnings.append(
                f"{field_name}={value:g} is outside the industry benchmark {low:g}-{high:g}: {description}."
            )

    # Logical consistency prompts.
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= VARIABLE_COST_WARNING_LEVEL:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of revenue, leaving little contribution margin."
        )
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily exposure is zero; no orders will be forecast.")
    if project.subsidy_rate > SUBSIDY_WARNING_LEVEL:
        warnings.append("Platform subsidy rate above 20% is unusually high and may not be sustainable.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero.")
    if not project.city:
        warnings.append("City is empty.")
    if not project.area:
        warnings.append("Region (area) is empty.")
    if not project.business_circle_type:
        warnings.append("Business district type is empty; default location factor 1.0 will be used.")

    return errors, warnings
