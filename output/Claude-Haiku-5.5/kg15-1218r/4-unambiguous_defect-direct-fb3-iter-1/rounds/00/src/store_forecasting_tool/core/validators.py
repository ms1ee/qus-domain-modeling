"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Any, List, Tuple

from .project_models import Project

# Industry-standard benchmark values for critical metrics.
BENCHMARKS = {
    "gross_margin_min": 0.60,        # gross margin after ingredients and packaging
    "ingredient_ratio_max": 0.35,    # ingredient cost as share of revenue
    "packaging_ratio_max": 0.06,     # packaging cost as share of revenue
    "rent_ratio_max": 0.10,          # rent as share of revenue
    "labor_ratio_max": 0.25,         # labor as share of revenue
    "conversion_rate_min": 0.30,     # in-store conversion rate
    "commission_and_fee_max": 0.25,  # commission + platform fee as share of revenue
    "payback_months_max": 24.0,      # target payback period
}

INVALID_NAME_CHARS = set('/\\:*?"<>|')


def _check_number(errors: List[str], label: str, value: Any, low: float, high: float) -> None:
    try:
        num = float(value)
    except (TypeError, ValueError):
        errors.append(f"{label} must be a number (got {value!r}).")
        return
    if not math.isfinite(num) or num < low or num > high:
        errors.append(f"{label} must be between {low:g} and {high:g} (got {value}).")


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns (errors, warnings). Errors block analysis; warnings are advisory
    prompts comparing the inputs against logic rules and industry benchmarks.
    """
    errors: List[str] = []
    warnings: List[str] = []

    name = str(project.name or "").strip()
    if not name:
        errors.append("Project name must not be empty.")
    elif any(ch in INVALID_NAME_CHARS for ch in name):
        errors.append("Project name must not contain any of / \\ : * ? \" < > |.")

    _check_number(errors, "Longitude", project.longitude, -180, 180)
    _check_number(errors, "Latitude", project.latitude, -90, 90)
    _check_number(errors, "Average item price", project.avg_item_price, 0.01, 1000)
    _check_number(errors, "Daily customers", project.daily_customers, 0, 1_000_000)
    _check_number(errors, "Conversion rate", project.conversion_rate, 0, 1)
    _check_number(errors, "Ingredient cost ratio", project.ingredient_cost_ratio, 0, 1)
    _check_number(errors, "Packaging cost ratio", project.packaging_cost_ratio, 0, 1)
    _check_number(errors, "Commission rate", project.commission_rate, 0, 1)
    _check_number(errors, "Platform fee rate", project.platform_fee_rate, 0, 1)
    _check_number(errors, "Monthly rent", project.monthly_rent, 0, 1e9)
    _check_number(errors, "Monthly labor cost", project.monthly_labor_cost, 0, 1e9)
    _check_number(errors, "Monthly marketing cost", project.monthly_marketing_cost, 0, 1e9)
    _check_number(errors, "Initial investment", project.initial_investment, 0, 1e10)
    _check_number(errors, "Platform subsidy rate", project.platform_subsidy_rate, 0, 0.5)
    _check_number(errors, "Price elasticity coefficient", project.price_elasticity, 0, 10)
    _check_number(errors, "Category influence factor", project.category_influence_factor, 0, 5)

    categories = project.categories or {}
    if not categories:
        warnings.append("No category composition provided; a neutral category match is used.")
    else:
        ratio_sum = 0.0
        for cat_name, ratio in categories.items():
            try:
                value = float(ratio)
            except (TypeError, ValueError):
                errors.append(f"Category '{cat_name}' ratio must be a number.")
                continue
            if not 0 <= value <= 1:
                errors.append(f"Category '{cat_name}' ratio must be between 0 and 1 (got {value}).")
            ratio_sum += value
        if abs(ratio_sum - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {ratio_sum:.2f}; expected 1.00.")

    if not errors:
        variable_ratio = (
            project.ingredient_cost_ratio
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate
        )
        if variable_ratio >= 1:
            errors.append(
                "Variable cost ratios add up to 100% or more of revenue; "
                "the contribution margin is not positive."
            )
        if project.ingredient_cost_ratio > BENCHMARKS["ingredient_ratio_max"]:
            warnings.append(
                f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} exceeds the "
                f"benchmark of {BENCHMARKS['ingredient_ratio_max']:.0%}."
            )
        if project.packaging_cost_ratio > BENCHMARKS["packaging_ratio_max"]:
            warnings.append(
                f"Packaging cost ratio {project.packaging_cost_ratio:.0%} exceeds the "
                f"benchmark of {BENCHMARKS['packaging_ratio_max']:.0%}."
            )
        if project.conversion_rate < BENCHMARKS["conversion_rate_min"]:
            warnings.append(
                f"Conversion rate {project.conversion_rate:.0%} is below the benchmark of "
                f"{BENCHMARKS['conversion_rate_min']:.0%}."
            )
        fee_total = project.commission_rate + project.platform_fee_rate
        if fee_total > BENCHMARKS["commission_and_fee_max"]:
            warnings.append(
                f"Commission plus platform fee ({fee_total:.0%}) exceeds the benchmark of "
                f"{BENCHMARKS['commission_and_fee_max']:.0%}."
            )
        if project.daily_customers == 0:
            warnings.append("Daily customers is zero; no orders can be forecast.")
        if project.platform_subsidy_rate > 0 and project.price_elasticity == 0:
            warnings.append(
                "A platform subsidy is set but price elasticity is zero; the subsidy has no demand effect."
            )

    return errors, warnings
