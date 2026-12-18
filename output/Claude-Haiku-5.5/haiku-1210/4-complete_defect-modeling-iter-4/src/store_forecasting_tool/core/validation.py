"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from typing import Dict, List, Tuple

from .project_models import Project

# parameterName -> (minValue, maxValue)
VALIDATION_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
    "subsidy_rate": (0.0, 1.0),
    "price_elasticity_coefficient": (0.0, 10.0),
    "category_influence_factor": (0.0, 5.0),
}

# Industry-standard reference values for critical metrics.
INDUSTRY_BENCHMARKS: Dict[str, float] = {
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "labor_cost_ratio": 0.25,
    "rent_cost_ratio": 0.08,
    "marketing_cost_ratio": 0.05,
    "conversion_rate": 0.15,
    "gross_profit_margin": 0.60,
    "net_profit_margin": 0.10,
    "payback_period_months": 24.0,
}


def get_benchmark(metric_name: str) -> float:
    """Return the industry benchmark value for a metric."""
    return INDUSTRY_BENCHMARKS[metric_name]


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors are hard range/consistency violations;
        warnings are logical consistency prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    for param, (low, high) in VALIDATION_RULES.items():
        value = getattr(project, param)
        if not (low <= value <= high):
            errors.append(
                f"{param} = {value:g} is outside the allowed range [{low:g}, {high:g}]."
            )

    if not project.name:
        errors.append("Store name must not be empty.")

    if not project.categories:
        warnings.append("No product categories were provided.")
    else:
        for cat_name, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{cat_name}' proportion {ratio:g} must be within [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2%}; they are expected to sum to 100%."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios add up to {variable_ratio:.2%} of revenue; "
            "the store can never be profitable."
        )
    elif variable_ratio > 0.70:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.2%} of revenue, which leaves little margin."
        )

    if project.conversion_rate > 0.30:
        warnings.append(
            f"In-store conversion rate {project.conversion_rate:.2%} is unusually high "
            f"(benchmark {INDUSTRY_BENCHMARKS['conversion_rate']:.0%})."
        )
    if project.ingredient_cost_ratio > 0.40:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.2%} is well above the "
            f"benchmark of {INDUSTRY_BENCHMARKS['ingredient_cost_ratio']:.0%}."
        )
    if project.subsidy_rate > 0.20:
        warnings.append(
            f"Platform subsidy rate {project.subsidy_rate:.2%} is unusually high and will "
            "significantly erode customer unit price."
        )
    if project.price_elasticity_coefficient == 0 and project.subsidy_rate > 0:
        warnings.append("Price elasticity is 0: the subsidy will not change order volume.")
    if project.daily_customers == 0:
        warnings.append("Daily passing customers is 0: the forecast will be zero.")

    return errors, warnings
