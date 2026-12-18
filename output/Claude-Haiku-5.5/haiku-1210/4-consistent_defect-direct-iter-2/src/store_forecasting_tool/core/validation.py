"""Range checks, logical consistency checks and industry benchmark comparisons."""
from __future__ import annotations

from typing import List, Tuple

from .project_models import Project

RANGE_RULES = {
    "avg_item_price": (0.01, 500.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1000000000.0),
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
}

INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.25, 0.35, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.08, "Packaging cost ratio"),
    "conversion_rate": (0.20, 0.45, "Order conversion rate"),
    "commission_rate": (0.05, 0.20, "Delivery commission rate"),
    "platform_fee_rate": (0.00, 0.06, "Platform service fee rate"),
}

GROSS_MARGIN_BENCHMARK = 0.60
PAYBACK_BENCHMARK_MONTHS = 24.0


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")

    for field_name, label in (
        ("city", "City"),
        ("area", "Area"),
        ("business_circle_type", "Business district type"),
    ):
        if not getattr(project, field_name):
            warnings.append(f"{label} is empty; the default location factor will be used.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = getattr(project, field_name)
        if not (low <= value <= high):
            errors.append(
                f"{field_name} = {value:g} is outside the valid range [{low:g}, {high:g}]."
            )

    if project.longitude == 0.0 and project.latitude == 0.0:
        warnings.append("Coordinates (0, 0) look like placeholders; please check the location.")

    if not project.categories:
        warnings.append("No category composition was given.")
    else:
        for category, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{category}' ratio {ratio:g} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.02:
            warnings.append(f"Category proportions sum to {total:.1%}, expected 100%.")

    cost_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient, packaging, commission, platform fee) reach or "
            "exceed 100% of price, so no contribution margin is possible."
        )
    elif cost_ratio >= 0.85:
        warnings.append(
            f"Variable cost ratios total {cost_ratio:.1%}, leaving very little contribution margin."
        )

    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily customer exposure is zero.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")

    for field_name, (low, high, label) in INDUSTRY_BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{label}: current {value:.1%}, industry benchmark {low:.0%}-{high:.0%}."
            )

    return errors, warnings
