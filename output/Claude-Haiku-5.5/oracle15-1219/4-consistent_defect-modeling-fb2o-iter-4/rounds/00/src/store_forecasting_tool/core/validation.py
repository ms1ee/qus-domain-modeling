"""Range checks and logical-consistency prompts for project parameters."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .benchmarks import BENCHMARKS
from .project_models import Project

# Inclusive valid ranges for numeric parameters.
RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (1.0, 100000.0),
    "conversion_rate": (0.01, 1.0),
    "ingredient_cost_ratio": (0.05, 0.80),
    "packaging_cost_ratio": (0.0, 0.25),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 5_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.40),
    "platform_fee_rate": (0.0, 0.30),
    "initial_investment": (0.0, 50_000_000.0),
    "subsidy_rate": (0.0, 0.50),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

_FORBIDDEN_NAME_CHARS = set('/\\:*?"<>|')


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project invalid; warnings are
        logical-consistency prompts and benchmark comparisons.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    elif any(ch in _FORBIDDEN_NAME_CHARS for ch in project.name):
        errors.append("Project name must not contain path separators or special characters.")
    if not project.city:
        errors.append("City must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = float(getattr(project, field_name))
        if math.isnan(value) or not (low <= value <= high):
            errors.append(f"{field_name}={value} is outside the valid range [{low}, {high}].")

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        if any(ratio < 0 for ratio in project.categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalised to 1.00."
            )

    # Logical consistency prompts.
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; "
            "the store is unlikely to be profitable."
        )
    if project.conversion_rate > 0.6:
        warnings.append("Conversion rate above 60% is unusually high; please confirm.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be reported as 0.")
    if project.subsidy_rate > 0.2:
        warnings.append("Platform subsidy above 20% may erode margins significantly.")
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"] * 1.3:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} is well above the "
            f"benchmark of {BENCHMARKS['ingredient_cost_ratio']:.0%}."
        )
    if project.conversion_rate < BENCHMARKS["conversion_rate"] * 0.5:
        warnings.append(
            f"Conversion rate {project.conversion_rate:.0%} is well below the benchmark of "
            f"{BENCHMARKS['conversion_rate']:.0%}."
        )
    return errors, warnings
