"""Range checks and logical consistency checks for project parameters."""

from __future__ import annotations

from typing import Any, Dict, List

from .benchmarks import BENCHMARKS

BENCHMARK_CHECKED_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
RATIO_FIELDS = BENCHMARK_CHECKED_FIELDS
MONEY_FIELDS = ("monthly_rent", "monthly_labor_cost", "monthly_marketing_cost", "initial_investment")


def validate_project(project: Any) -> Dict[str, List[str]]:
    """Validate a project.

    Returns a dictionary with ``errors`` (hard range violations) and
    ``warnings`` (logical consistency prompts and benchmark deviations).
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Store name must not be empty.")
    if not -90.0 <= project.latitude <= 90.0:
        errors.append("Latitude must be between -90 and 90.")
    if not -180.0 <= project.longitude <= 180.0:
        errors.append("Longitude must be between -180 and 180.")
    if project.avg_item_price <= 0:
        errors.append("Average item price must be greater than zero.")
    if project.daily_customers < 0:
        errors.append("Daily customer exposure must not be negative.")

    for field in RATIO_FIELDS:
        value = getattr(project, field)
        if not 0.0 <= value <= 1.0:
            errors.append(f"{field} must be between 0 and 1 (got {value}).")

    for field in MONEY_FIELDS:
        if getattr(project, field) < 0:
            errors.append(f"{field} must not be negative.")

    categories = project.categories
    if len(categories) != 3:
        warnings.append(f"Three-level category composition expected, got {len(categories)} categories.")
    if any(p < 0 for p in categories.values()):
        errors.append("Category proportions must not be negative.")
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        warnings.append(f"Category proportions sum to {total:.3f}, expected 1.0.")

    subsidy = float(getattr(project, "subsidy_rate", 0.05))
    elasticity = float(getattr(project, "price_elasticity", 1.5))
    influence = getattr(project, "category_influence", {}) or {}
    if not 0.0 <= subsidy <= 1.0:
        errors.append("Platform subsidy rate must be between 0 and 1.")
    if elasticity < 0:
        errors.append("Price elasticity coefficient must not be negative.")
    for name, factor in influence.items():
        if factor <= 0:
            errors.append(f"Category influence factor for '{name}' must be positive.")

    variable_ratio = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append("Variable cost ratios add up to 100% or more: every order would lose money.")
    elif variable_ratio > 0.85:
        warnings.append(f"Variable cost ratios add up to {variable_ratio:.0%}, leaving a very thin margin.")

    for field in BENCHMARK_CHECKED_FIELDS:
        bench = BENCHMARKS.get(field)
        value = getattr(project, field)
        if bench is not None and not bench.is_within(value):
            warnings.append(
                f"{field} = {value:.3f} is outside the industry benchmark range "
                f"{bench.low:.2f}-{bench.high:.2f}."
            )

    revenue_estimate = (
        project.daily_customers * project.conversion_rate * 30.0
        * project.avg_item_price * (1.0 - subsidy)
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if revenue_estimate > 0:
        if fixed_costs / revenue_estimate > 0.60:
            warnings.append("Fixed monthly costs exceed 60% of the rough revenue estimate.")
        labor_ratio = project.monthly_labor_cost / revenue_estimate
        bench = BENCHMARKS["labor_cost_ratio"]
        if not bench.is_within(labor_ratio):
            warnings.append(
                f"Labor cost ratio {labor_ratio:.1%} is outside the benchmark "
                f"{bench.low:.0%}-{bench.high:.0%}."
            )
    elif fixed_costs > 0:
        warnings.append("Rough revenue estimate is zero while fixed costs are positive.")

    return {"errors": errors, "warnings": warnings}
