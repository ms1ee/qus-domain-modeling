"""Range checks, logical consistency checks and industry benchmark comparisons."""
from __future__ import annotations

from typing import List, Tuple

from .project_models import Project

DAYS_PER_MONTH = 30

# (minimum, maximum); None means unbounded. Violations are errors.
HARD_LIMITS = {
    "avg_item_price": (0.01, None),
    "daily_customers": (0.0, None),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "monthly_rent": (0.0, None),
    "monthly_labor_cost": (0.0, None),
    "monthly_marketing_cost": (0.0, None),
    "initial_investment": (0.0, None),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 10.0),
    "category_influence": (0.1, 3.0),
}

# Industry-standard benchmark ranges. Violations are warnings.
BENCHMARKS = {
    "conversion_rate": (0.10, 0.45, "industry typical 10%-45%"),
    "ingredient_cost_ratio": (0.25, 0.40, "chain restaurants typically 25%-40% of price"),
    "packaging_cost_ratio": (0.02, 0.08, "typical packaging share 2%-8%"),
    "commission_rate": (0.00, 0.20, "delivery commission typically 0%-20%"),
    "platform_fee_rate": (0.00, 0.06, "platform service fee typically 0%-6%"),
    "avg_item_price": (15.0, 120.0, "typical per-order price 15-120 CNY"),
}


def _check_range(errors: List[str], value: float, field: str) -> None:
    low, high = HARD_LIMITS[field]
    if value < low or (high is not None and value > high):
        bound = f">= {low}" if high is None else f"between {low} and {high}"
        errors.append(f"{field} = {value} is out of range (must be {bound})")


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Store name must not be empty")
    if not -90 <= project.latitude <= 90:
        errors.append(f"latitude = {project.latitude} must be between -90 and 90")
    if not -180 <= project.longitude <= 180:
        errors.append(f"longitude = {project.longitude} must be between -180 and 180")

    for field in HARD_LIMITS:
        _check_range(errors, float(getattr(project, field)), field)

    for field, (low, high, note) in BENCHMARKS.items():
        value = float(getattr(project, field))
        if value < low or value > high:
            warnings.append(f"{field} = {value} is outside the benchmark ({note})")

    # Category composition checks
    if not project.categories:
        errors.append("At least one category ratio is required")
    else:
        for cat, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"category '{cat}' ratio {ratio} must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"category ratios sum to {total:.3f}, expected 1.000")

    # Logical consistency checks
    variable_ratio = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"variable cost ratio {variable_ratio:.2f} leaves almost no contribution margin"
        )
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be zero")

    est_monthly_revenue = (
        project.daily_customers * project.conversion_rate
        * project.avg_item_price * DAYS_PER_MONTH
    )
    fixed_monthly = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if est_monthly_revenue > 0 and fixed_monthly > est_monthly_revenue * 0.6:
        warnings.append(
            "fixed monthly costs exceed 60% of estimated gross revenue; check rent and labor inputs"
        )
    if project.platform_subsidy_rate > 0.10:
        warnings.append("platform subsidy rate above 10% may erode brand price perception")

    return errors, warnings
