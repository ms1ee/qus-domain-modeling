"""Input validation: range checks, logical consistency prompts and benchmark warnings."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .benchmarks import format_metric_value, get_benchmark, meets_benchmark

if TYPE_CHECKING:
    from .project_models import Project

KNOWN_CIRCLE_TYPES: tuple[str, ...] = (
    "commercial",
    "office",
    "residential",
    "university",
    "tourist",
    "transit",
    "community",
)


def _check_range(messages: list[str], label: str, value: float, low: float, high: float) -> None:
    if value < low or value > high:
        messages.append(f"{label} = {value} is outside the valid range [{low}, {high}].")


def _benchmark_warning(
    warnings: list[str], metric_name: str, value: float, label: str
) -> None:
    if meets_benchmark(metric_name, value) is False:
        benchmark = get_benchmark(metric_name)
        if benchmark is None:
            return
        direction = "above" if not benchmark.higher_is_better else "below"
        warnings.append(
            f"{label} of {format_metric_value(metric_name, value)} is {direction} the "
            f"industry benchmark of {format_metric_value(metric_name, benchmark.industry_value)}."
        )


def validate_project(project: "Project") -> dict[str, list[str]]:
    """Validate project inputs.

    Returns a dictionary with two lists: "errors" (must be fixed) and
    "warnings" (logical consistency or benchmark prompts the user may accept).
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    if not project.city:
        errors.append("City must not be empty.")
    if not project.area:
        warnings.append("Region (area) is empty.")

    circle = project.business_circle_type.strip().lower()
    if not any(known in circle for known in KNOWN_CIRCLE_TYPES):
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not recognised; "
            "an exposure factor of 1.0 will be used."
        )

    _check_range(errors, "Longitude", project.longitude, -180.0, 180.0)
    _check_range(errors, "Latitude", project.latitude, -90.0, 90.0)

    if project.avg_item_price <= 0:
        errors.append("Average item price must be greater than 0.")
    elif project.avg_item_price > 500:
        warnings.append("Average item price above 500 is unusually high for a chain restaurant.")

    _check_range(errors, "Daily customer flow", project.daily_customers, 0.0, 1_000_000.0)
    _check_range(errors, "In-store conversion rate", project.conversion_rate, 0.0, 1.0)
    if project.conversion_rate > 0.6:
        warnings.append("In-store conversion rate above 60% is unusually optimistic.")

    ratio_fields = (
        ("Ingredient cost ratio", project.ingredient_cost_ratio),
        ("Packaging cost ratio", project.packaging_cost_ratio),
        ("Platform commission rate", project.commission_rate),
        ("Platform fee rate", project.platform_fee_rate),
    )
    for label, value in ratio_fields:
        _check_range(errors, label, value, 0.0, 1.0)

    cost_fields = (
        ("Monthly rent", project.monthly_rent),
        ("Monthly labor cost", project.monthly_labor_cost),
        ("Monthly marketing cost", project.monthly_marketing_cost),
        ("Initial investment", project.initial_investment),
    )
    for label, value in cost_fields:
        if value < 0:
            errors.append(f"{label} must not be negative.")

    if not project.categories:
        errors.append("At least one category is required.")
    for category_name, ratio in project.categories.items():
        if not category_name:
            errors.append("Category names must not be empty.")
        _check_range(errors, f"Category proportion '{category_name}'", ratio, 0.0, 1.0)
    total_proportion = sum(project.categories.values())
    if project.categories and abs(total_proportion - 1.0) > 0.01:
        warnings.append(
            f"Category proportions sum to {total_proportion:.2%} instead of 100%; "
            "the mix will be treated as provided."
        )

    variable_ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio_sum >= 1.0:
        errors.append(
            f"Variable cost ratios sum to {variable_ratio_sum:.2%}, which leaves no contribution margin."
        )
    elif variable_ratio_sum > 0.8:
        warnings.append(
            f"Variable cost ratios sum to {variable_ratio_sum:.2%}; the contribution margin is very thin."
        )

    _check_range(errors, "Platform subsidy rate", project.platform_subsidy_rate, 0.0, 0.5)
    _check_range(errors, "Price elasticity coefficient", project.price_elasticity_coefficient, 0.0, 5.0)
    if not 0.5 <= project.category_influence_factor <= 1.5:
        warnings.append(
            f"Category influence factor {project.category_influence_factor} is outside the typical range [0.5, 1.5]."
        )

    _benchmark_warning(warnings, "ingredient_cost_ratio", project.ingredient_cost_ratio, "Ingredient cost ratio")
    _benchmark_warning(warnings, "packaging_cost_ratio", project.packaging_cost_ratio, "Packaging cost ratio")
    _benchmark_warning(warnings, "commission_rate", project.commission_rate, "Platform commission rate")

    revenue_estimate = project.rough_monthly_revenue()
    if revenue_estimate > 0:
        rent_ratio = project.monthly_rent / revenue_estimate
        labor_ratio = project.monthly_labor_cost / revenue_estimate
        _benchmark_warning(warnings, "rent_cost_ratio", rent_ratio, "Rent-to-revenue ratio")
        _benchmark_warning(warnings, "labor_cost_ratio", labor_ratio, "Labor-to-revenue ratio")
        _benchmark_warning(warnings, "conversion_rate", project.conversion_rate, "In-store conversion rate")
    elif errors == []:
        warnings.append("Estimated monthly revenue is zero; check customer flow and conversion rate.")

    return {"errors": errors, "warnings": warnings}
