"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from typing import Dict, List, Tuple

from .project_models import Project

RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 5_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

# (lower, upper, note) industry benchmark ranges for critical metrics
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.20, 0.40, "in-store conversion typically 20%-40%"),
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost typically 28%-35% of revenue"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging typically 3%-6% of revenue"),
    "commission_rate": (0.00, 0.15, "commission typically 0%-15%"),
    "platform_fee_rate": (0.00, 0.20, "platform fee typically 0%-20%"),
    "platform_subsidy_rate": (0.00, 0.10, "platform subsidy typically 0%-10%"),
    "price_elasticity": (1.0, 2.0, "restaurant price elasticity typically 1.0-2.0"),
}


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project. Errors make the project unusable."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}].")

    for field_name, (low, high, note) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            warnings.append(f"{field_name}={value} is outside the industry benchmark ({note}).")

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        negative = [k for k, v in project.categories.items() if v < 0]
        if negative:
            errors.append(f"Category ratios must not be negative: {', '.join(negative)}.")
        total = sum(project.categories.values())
        if total <= 0:
            errors.append("Category ratios must sum to a positive value.")
        elif abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.3f}; they will be normalized to 1.")

    cogs_ratio = project.ingredient_cost_ratio + project.packaging_cost_ratio
    if cogs_ratio >= 0.9:
        errors.append("Ingredient plus packaging cost ratio is too high; almost no gross margin remains.")
    elif cogs_ratio > 0.6:
        warnings.append("Ingredient plus packaging cost ratio exceeds 60%; gross margin will be thin.")

    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("conversion_rate is zero; no orders will be forecast.")

    rough_revenue = project.avg_item_price * project.daily_customers * project.conversion_rate * 30
    fixed_monthly = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if rough_revenue > 0 and fixed_monthly > rough_revenue:
        warnings.append("Fixed monthly costs exceed the rough revenue estimate; check the inputs.")

    if abs(project.longitude) < 1e-9 and abs(project.latitude) < 1e-9:
        warnings.append("Coordinates are (0, 0); please provide the real store location.")

    if not str(project.city).strip():
        warnings.append("City is empty.")

    return errors, warnings
