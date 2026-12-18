"""Input range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from typing import List, Tuple

from .project_models import Project

DAYS_PER_MONTH = 30

RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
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
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.0, 3.0),
}

# Industry-standard benchmark ranges for critical ratio metrics.
BENCHMARKS = {
    "conversion_rate": (0.10, 0.35),
    "ingredient_cost_ratio": (0.25, 0.35),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.08),
    "platform_subsidy_rate": (0.00, 0.10),
    "price_elasticity": (1.0, 2.5),
}

# Benchmarks expressed as share of estimated monthly revenue.
REVENUE_BENCHMARKS = {
    "monthly_rent": (0.05, 0.12),
    "monthly_labor_cost": (0.20, 0.30),
    "monthly_marketing_cost": (0.02, 0.05),
}

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "tourist",
    "university",
    "residential",
    "transit",
    "mixed",
)


def check_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are hard violations of input
    ranges or logic; warnings are logical consistency prompts and benchmark
    deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Store name is required.")
    if not project.city:
        errors.append("City is required.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = getattr(project, field_name)
        if not (low <= value <= high):
            errors.append(f"{field_name} = {value} is outside the allowed range [{low}, {high}].")

    if not project.categories:
        errors.append("At least one product category is required.")
    else:
        if any(share < 0 for share in project.categories.values()):
            errors.append("Category shares must not be negative.")
        total_share = sum(project.categories.values())
        if abs(total_share - 1.0) > 0.01:
            errors.append(f"Category proportions sum to {total_share:.2%}, expected 100%.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredients, packaging, commission, platform fee) "
            "total 100% or more of price; contribution margin is not positive."
        )

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a standard type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}); default location factor will be used."
        )

    for field_name, (low, high) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{field_name} = {value} is outside the industry benchmark range {low}-{high}."
            )

    estimated_monthly_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    if estimated_monthly_revenue > 0:
        for field_name, (low, high) in REVENUE_BENCHMARKS.items():
            ratio = getattr(project, field_name) / estimated_monthly_revenue
            if ratio < low or ratio > high:
                warnings.append(
                    f"{field_name} is {ratio:.1%} of estimated monthly revenue; "
                    f"benchmark range is {low:.0%}-{high:.0%}."
                )
        fixed_monthly = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
        if fixed_monthly > estimated_monthly_revenue:
            warnings.append(
                "Estimated monthly revenue is below fixed monthly costs (rent, labor, marketing); "
                "the store is unlikely to be profitable under these inputs."
            )
    else:
        warnings.append("Estimated monthly revenue is zero; check traffic, conversion and price inputs.")

    if project.platform_subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("Platform subsidy is set but price elasticity is zero, so it has no effect on demand.")

    return errors, warnings
