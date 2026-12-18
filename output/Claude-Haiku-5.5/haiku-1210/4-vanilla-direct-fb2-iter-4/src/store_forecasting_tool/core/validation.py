"""Parameter range checks, logical consistency checks and benchmark comparison."""

from __future__ import annotations

from typing import List, Tuple

from .constants import (
    BENCHMARKS,
    LOCATION_EXPOSURE_FACTORS,
    MAX_PAYBACK_MONTHS,
    OPERATING_DAYS_PER_MONTH,
)
from .project_models import Project


def _check_range(errors: List[str], label: str, value: float,
                 low: float, high: float) -> None:
    if value < low or value > high:
        errors.append(f"{label} = {value:g} is outside the allowed range [{low:g}, {high:g}]")


def _check_benchmark(warnings: List[str], label: str, value: float, key: str) -> None:
    low, high = BENCHMARKS[key]
    if value < low or value > high:
        warnings.append(
            f"{label} = {value:.1%} is outside the industry benchmark "
            f"[{low:.0%}, {high:.0%}]"
        )


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are hard range or logical
    violations; warnings are soft logical prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    # ---- Hard range checks -------------------------------------------------
    _check_range(errors, "avg_item_price", project.avg_item_price, 1, 1000)
    _check_range(errors, "daily_customers", project.daily_customers, 0, 100000)
    _check_range(errors, "conversion_rate", project.conversion_rate, 0, 1)
    _check_range(errors, "ingredient_cost_ratio", project.ingredient_cost_ratio, 0, 1)
    _check_range(errors, "packaging_cost_ratio", project.packaging_cost_ratio, 0, 0.5)
    _check_range(errors, "commission_rate", project.commission_rate, 0, 0.5)
    _check_range(errors, "platform_fee_rate", project.platform_fee_rate, 0, 0.5)
    _check_range(errors, "monthly_rent", project.monthly_rent, 0, 10_000_000)
    _check_range(errors, "monthly_labor_cost", project.monthly_labor_cost, 0, 10_000_000)
    _check_range(errors, "monthly_marketing_cost", project.monthly_marketing_cost, 0, 10_000_000)
    _check_range(errors, "initial_investment", project.initial_investment, 0, 1_000_000_000)
    _check_range(errors, "longitude", project.longitude, -180, 180)
    _check_range(errors, "latitude", project.latitude, -90, 90)
    _check_range(errors, "platform_subsidy_rate", project.platform_subsidy_rate, 0, 0.5)
    _check_range(errors, "price_elasticity", project.price_elasticity, 0, 5)
    _check_range(errors, "category_influence_factor", project.category_influence_factor, 0.1, 3.0)

    if not project.name.strip():
        errors.append("Project name must not be empty")

    # ---- Category composition ---------------------------------------------
    if not project.categories:
        errors.append("At least one category ratio is required")
    else:
        for cat_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{cat_name}' ratio {ratio:g} must be within [0, 1]")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category ratios must sum to 100% (currently {total:.1%})")

    # ---- Logical consistency ----------------------------------------------
    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios total {variable_ratio:.1%}, which is at or above 100% of price"
        )

    if project.business_circle_type.strip().lower() not in LOCATION_EXPOSURE_FACTORS:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(LOCATION_EXPOSURE_FACTORS)}); default exposure factor will be used"
        )
    if not project.city.strip():
        warnings.append("City is empty")
    if not project.area.strip():
        warnings.append("Region (area) is empty")
    if project.platform_subsidy_rate > 0.10:
        warnings.append(
            f"Platform subsidy rate {project.platform_subsidy_rate:.1%} is unusually high"
        )
    if project.daily_customers == 0 or project.conversion_rate == 0:
        warnings.append("Traffic or conversion is zero; predicted orders will be zero")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero")

    # ---- Benchmark comparison ---------------------------------------------
    _check_benchmark(warnings, "Ingredient cost ratio", project.ingredient_cost_ratio,
                     "ingredient_cost_ratio")
    _check_benchmark(warnings, "Packaging cost ratio", project.packaging_cost_ratio,
                     "packaging_cost_ratio")
    _check_benchmark(warnings, "Commission rate", project.commission_rate, "commission_rate")
    _check_benchmark(warnings, "Platform fee rate", project.platform_fee_rate,
                     "platform_fee_rate")
    _check_benchmark(warnings, "Conversion rate", project.conversion_rate, "conversion_rate")

    estimated_monthly_revenue = (project.avg_item_price * project.daily_customers
                                 * project.conversion_rate * OPERATING_DAYS_PER_MONTH)
    if estimated_monthly_revenue > 0 and not errors:
        _check_benchmark(warnings, "Estimated rent-to-revenue ratio",
                         project.monthly_rent / estimated_monthly_revenue, "rent_cost_ratio")
        _check_benchmark(warnings, "Estimated labor-to-revenue ratio",
                         project.monthly_labor_cost / estimated_monthly_revenue,
                         "labor_cost_ratio")
        _check_benchmark(warnings, "Estimated marketing-to-revenue ratio",
                         project.monthly_marketing_cost / estimated_monthly_revenue,
                         "marketing_cost_ratio")

    return errors, warnings


__all__ = ["validate_project", "MAX_PAYBACK_MONTHS"]
