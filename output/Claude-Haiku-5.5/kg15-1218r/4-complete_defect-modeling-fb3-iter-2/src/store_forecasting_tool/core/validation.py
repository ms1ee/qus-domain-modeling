"""Range checks, logical consistency checks and benchmark comparisons."""

from __future__ import annotations

from .config import (
    BENCHMARK_DEVIATION_TOLERANCE,
    BENCHMARKS,
    CATEGORY_TOLERANCE,
    KNOWN_BUSINESS_CIRCLE_TYPES,
)
from .project_models import Project


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project.

    Errors are violations of valid ranges or hard logical rules.
    Warnings are benchmark deviations and soft consistency prompts.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    if not project.city:
        errors.append("City must not be empty.")
    if not project.area:
        errors.append("Region (area) must not be empty.")
    if project.business_circle_type.lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(sorted(KNOWN_BUSINESS_CIRCLE_TYPES))}); default exposure will be used."
        )

    for metric, (low, high, benchmark) in BENCHMARKS.items():
        value = getattr(project, metric)
        if value < low or value > high:
            errors.append(f"{metric} = {value} is outside the valid range [{low}, {high}].")
        elif benchmark:
            deviation = abs(value - benchmark) / benchmark
            if deviation > BENCHMARK_DEVIATION_TOLERANCE:
                warnings.append(
                    f"{metric} = {value} deviates {deviation:.0%} from the industry benchmark {benchmark}."
                )

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for cat_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{cat_name}' proportion {ratio} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_TOLERANCE:
            errors.append(f"Category proportions sum to {total:.2%}, expected 100%.")

    if not 0.0 <= project.subsidy_rate <= 0.5:
        errors.append("Platform subsidy rate must be between 0% and 50%.")
    if not 0.0 <= project.price_elasticity <= 5.0:
        errors.append("Price elasticity coefficient must be between 0 and 5.")
    if not 0.1 <= project.category_factor <= 3.0:
        errors.append("Category influence factor must be between 0.1 and 3.0.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append("Variable cost ratios reach 100% or more of the price; the store can never be profitable.")
    elif variable_ratio >= 0.8:
        warnings.append(f"Variable cost ratios total {variable_ratio:.0%} of price; the contribution margin is very thin.")

    if project.conversion_rate * project.daily_customers < 1:
        warnings.append("Expected in-store customers per day is below 1; check conversion rate and passenger flow.")

    if project.monthly_rent + project.monthly_labor_cost > project.avg_item_price * project.daily_customers * 30:
        warnings.append("Rent plus labor exceeds the gross passenger-flow revenue ceiling; check inputs for consistency.")

    return errors, warnings
