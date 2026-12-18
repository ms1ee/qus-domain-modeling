"""Parameter validation: range checks, logical consistency and benchmark prompts."""
from __future__ import annotations

import math
from typing import List, Tuple

from ..core.constants import BENCHMARKS, BUSINESS_CIRCLE_EXPOSURE
from .project_models import Project

# name -> (minimum, maximum) allowed range
RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.01, 5.0),
    "monthly_rent": (0.0, 1e9),
    "monthly_labor_cost": (0.0, 1e9),
    "monthly_marketing_cost": (0.0, 1e9),
    "initial_investment": (0.0, 1e10),
}


def _read_number(project: Project, name: str, errors: List[str]):
    try:
        value = float(getattr(project, name))
    except (AttributeError, TypeError, ValueError):
        errors.append(f"{name} must be a number.")
        return None
    if math.isnan(value) or math.isinf(value):
        errors.append(f"{name} must be a finite number.")
        return None
    return value


def collect_issues(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project without raising."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    values = {}
    for name, (low, high) in RANGES.items():
        value = _read_number(project, name, errors)
        if value is None:
            continue
        values[name] = value
        if not (low <= value <= high):
            errors.append(f"{name}={value} is outside the allowed range [{low}, {high}].")

    # category structure
    categories = project.categories
    if not isinstance(categories, dict) or not categories:
        errors.append("categories must contain at least one category.")
    else:
        ratios = {}
        for cname, ratio in categories.items():
            try:
                r = float(ratio)
            except (TypeError, ValueError):
                errors.append(f"Category '{cname}' ratio must be a number.")
                continue
            if r < 0:
                errors.append(f"Category '{cname}' ratio must not be negative.")
            ratios[cname] = r
        total = sum(ratios.values())
        if total <= 0:
            errors.append("Category ratios must sum to a positive value.")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.3f}; they will be normalised to 1.0."
            )

    # logical consistency
    if "commission_rate" in values and "platform_fee_rate" in values:
        if values["commission_rate"] + values["platform_fee_rate"] >= 1.0:
            errors.append("commission_rate + platform_fee_rate must be below 1.")
    if "ingredient_cost_ratio" in values and "packaging_cost_ratio" in values:
        if values["ingredient_cost_ratio"] + values["packaging_cost_ratio"] >= 1.0:
            errors.append("ingredient + packaging cost ratios must be below 1.")
    if values.get("daily_customers", 0.0) > 0 and values.get("conversion_rate", 1.0) == 0.0:
        warnings.append("Daily customers are positive but conversion_rate is 0; no orders will be forecast.")
    if str(project.business_circle_type).strip().lower() not in BUSINESS_CIRCLE_EXPOSURE:
        warnings.append(
            f"Unknown business district type '{project.business_circle_type}'; "
            f"a neutral exposure factor of 1.0 will be used."
        )
    if values.get("initial_investment", 0.0) == 0.0:
        warnings.append("Initial investment is 0; payback period will be reported as 0 months.")

    # industry benchmark prompts
    for name, (low, high) in BENCHMARKS.items():
        if name in values and not (low <= values[name] <= high):
            warnings.append(
                f"{name} = {values[name]:.3f} is outside the industry benchmark range "
                f"[{low:.2f}, {high:.2f}]."
            )
    return errors, warnings


def validate_project(project: Project) -> List[str]:
    """Raise ValueError when hard errors exist; otherwise return the warning list."""
    errors, warnings = collect_issues(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
