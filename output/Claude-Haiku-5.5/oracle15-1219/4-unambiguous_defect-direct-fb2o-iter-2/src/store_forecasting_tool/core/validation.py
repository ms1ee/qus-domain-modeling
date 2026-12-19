"""Range checks, logical consistency prompts and benchmark comparisons."""
from __future__ import annotations

import math
from typing import List, Tuple

from ..analysis.prediction_engine import LOCATION_EXPOSURE_FACTORS
from .benchmarks import BENCHMARKS
from .project_models import Project

DAYS_PER_MONTH = 30

VALUE_RANGES = {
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
    "initial_investment": (0.0, 1e10),
}


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are hard range violations;
    warnings are logical-consistency prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in VALUE_RANGES.items():
        value = getattr(project, field_name, None)
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors.append(f"{field_name} must be numeric.")
            continue
        if math.isnan(number) or number < low or number > high:
            errors.append(f"{field_name}={value} is outside the valid range [{low}, {high}].")

    categories = project.categories or {}
    if not categories:
        warnings.append("No category composition supplied; a neutral category match factor is used.")
    else:
        for name, ratio in categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{name}' ratio {ratio} must be between 0 and 1.")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.1%}, not 100%; they will be normalised."
            )

    if str(project.business_circle_type).strip().lower() not in LOCATION_EXPOSURE_FACTORS:
        warnings.append(
            f"Unknown business district type '{project.business_circle_type}'; neutral exposure factor applied."
        )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, leaving almost no contribution margin."
        )

    ingredient_bench = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > ingredient_bench["max"]:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} exceeds the industry benchmark of "
            f"{ingredient_bench['max']:.0%}."
        )

    conversion_bench = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < conversion_bench["min"]:
        warnings.append(
            f"In-store conversion rate {project.conversion_rate:.0%} is below the benchmark of "
            f"{conversion_bench['min']:.0%}."
        )

    try:
        rough_revenue = (
            project.daily_customers * project.conversion_rate * project.avg_item_price * DAYS_PER_MONTH
        )
        fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
        if fixed_costs > 0 and rough_revenue < fixed_costs:
            warnings.append(
                "Estimated gross sales at the input volume do not cover rent, labor and marketing; "
                "check daily customers, conversion rate and item price."
            )
    except TypeError:
        pass

    return errors, warnings
