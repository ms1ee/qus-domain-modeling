"""Range checks, logical consistency checks and benchmark comparisons."""

from __future__ import annotations

import math
from typing import List, Tuple

from .benchmarks import (
    BENCHMARK_DEVIATION_WARNING,
    BENCHMARKED_FIELDS,
    CATEGORY_SUM_TOLERANCE,
    DAYS_PER_MONTH,
    FIELD_RANGES,
    KNOWN_BUSINESS_CIRCLE_TYPES,
)
from .project_models import Project


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project unusable; warnings are
        advisory (logical consistency prompts and benchmark comparisons).
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")
    for field_name, label in (
        ("city", "City"),
        ("area", "Region / area"),
        ("business_circle_type", "Business district type"),
    ):
        if not str(getattr(project, field_name)).strip():
            errors.append(f"{label} must not be empty.")

    # Range checks
    for field_name, (low, high, _bench, label) in FIELD_RANGES.items():
        value = getattr(project, field_name)
        if value is None or not math.isfinite(float(value)):
            errors.append(f"{label} must be a finite number.")
            continue
        if not low <= float(value) <= high:
            errors.append(
                f"{label} = {value} is outside the allowed range [{low}, {high}]."
            )

    # Category composition
    categories = project.categories or {}
    if not categories:
        errors.append("At least one category is required.")
    else:
        for cat_name, ratio in categories.items():
            if not 0.0 <= float(ratio) <= 1.0:
                errors.append(f"Category '{cat_name}' ratio {ratio} must be within [0, 1].")
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            errors.append(f"Category ratios must sum to 1.0 (current sum {total:.3f}).")

    # Logical consistency
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient + packaging + commission + platform fee) "
            "must stay below 100% of the item price."
        )

    circle = str(project.business_circle_type).strip().lower()
    if circle and circle not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}); a neutral exposure factor will be used."
        )

    if project.initial_investment <= 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")

    if project.commission_rate + project.platform_fee_rate > 0.3:
        warnings.append(
            "Commission plus platform fee exceeds 30% of revenue; review channel economics."
        )

    estimated_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if estimated_revenue > 0 and fixed_costs > 0.8 * estimated_revenue:
        warnings.append(
            "Fixed operating costs exceed 80% of the rough revenue estimate; "
            "the store may struggle to break even."
        )

    # Benchmark comparisons
    for field_name in BENCHMARKED_FIELDS:
        low, high, bench, label = FIELD_RANGES[field_name]
        value = float(getattr(project, field_name))
        if bench > 0 and abs(value - bench) / bench > BENCHMARK_DEVIATION_WARNING:
            warnings.append(
                f"{label} is {value:.3f}, far from the industry benchmark of {bench:.3f}."
            )

    return errors, warnings


def require_valid_project(project: Project) -> List[str]:
    """Raise ValueError when the project has errors; return the warnings otherwise."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("Invalid project:\n- " + "\n- ".join(errors))
    return warnings
