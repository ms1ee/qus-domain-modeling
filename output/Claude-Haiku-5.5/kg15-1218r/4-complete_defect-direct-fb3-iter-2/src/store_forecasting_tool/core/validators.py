"""Range checks, logical-consistency checks and industry benchmarks."""

from __future__ import annotations

from typing import Dict, List

from .project_models import Project

# Industry benchmark ranges (low, high). Values outside a range trigger warnings.
BENCHMARKS: Dict[str, tuple] = {
    "avg_item_price": (15.0, 80.0),
    "conversion_rate": (0.15, 0.40),
    "ingredient_cost_ratio": (0.25, 0.35),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.00, 0.18),
    "platform_fee_rate": (0.00, 0.06),
    "gross_margin": (0.55, 0.70),
    "rent_to_revenue": (0.05, 0.12),
    "labor_to_revenue": (0.20, 0.30),
    "payback_months": (0.0, 24.0),
}

# Hard range limits for input parameters (inclusive).
FIELD_RANGES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1e9),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.0, 3.0),
    "equipment_depreciation_years": (1.0, 15.0),
}

_BENCHMARKED_INPUTS = (
    "avg_item_price",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Validate a project.

    Returns a dict with two lists: ``"errors"`` (must be fixed) and
    ``"warnings"`` (logical consistency prompts and benchmark deviations).
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in FIELD_RANGES.items():
        value = getattr(project, field_name)
        if not low <= value <= high:
            errors.append(f"{field_name}={value:g} is outside the allowed range [{low:g}, {high:g}].")

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for cat_name, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' ratio {ratio:g} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.02:
            errors.append(f"Category proportions sum to {total:.2f}; they should sum to 1.00.")

    for field_name in _BENCHMARKED_INPUTS:
        value = getattr(project, field_name)
        low, high = BENCHMARKS[field_name]
        if not low <= value <= high:
            warnings.append(
                f"{field_name}={value:g} is outside the industry benchmark {low:g}-{high:g}."
            )

    variable_rate = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_rate >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_rate:.0%} of revenue; contribution margin would be nearly zero."
        )
    if project.commission_rate + project.platform_fee_rate > 0.3:
        warnings.append("Commission plus platform fee exceed 30% of revenue, which is unusually high.")

    est_monthly_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * 30.0
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if est_monthly_revenue > 0 and fixed_costs > 0.6 * est_monthly_revenue:
        warnings.append("Fixed costs exceed 60% of the estimated monthly revenue; check rent and labor inputs.")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is zero, so no orders will be forecast.")
    if project.subsidy_rate > 0.10:
        warnings.append("Platform subsidy above 10% is unusually high; verify the assumption.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")

    return {"errors": errors, "warnings": warnings}
