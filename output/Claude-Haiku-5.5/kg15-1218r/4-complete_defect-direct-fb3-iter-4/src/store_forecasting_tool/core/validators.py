"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

import re
from typing import List, Tuple

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial", "residential", "office", "university",
    "tourist", "transport", "community",
)

FIELD_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (1.0, 20000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 5_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
}

# Industry benchmark ranges for critical metrics (warnings only)
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "conversion_rate": (0.20, 0.50),
    "commission_rate": (0.05, 0.20),
    "platform_fee_rate": (0.00, 0.06),
}

_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|]')


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project."""
    errors: List[str] = []
    warnings: List[str] = []

    name = project.name or ""
    if not name.strip():
        errors.append("Project name must not be empty.")
    elif _UNSAFE_NAME.search(name) or ".." in name:
        errors.append("Project name must not contain path separators or characters such as \\ / : * ? \" < > |.")

    for field_name, (low, high) in FIELD_RANGES.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            errors.append(f"{field_name} = {value} is outside the allowed range [{low}, {high}].")

    categories = project.categories or {}
    if not categories:
        errors.append("At least one category is required.")
    else:
        for cat, ratio in categories.items():
            if not (0.0 <= float(ratio) <= 1.0):
                errors.append(f"Category '{cat}' ratio {ratio} must be between 0 and 1.")
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category ratios sum to {total:.2f}, expected 1.00.")

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business circle type '{project.business_circle_type}' is not one of the known types: "
            f"{', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}. A default factor of 1.0 will be used."
        )

    cost_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                  + project.commission_rate + project.platform_fee_rate)
    if cost_ratio >= 1.0:
        errors.append(f"Variable cost ratios add up to {cost_ratio:.2%}, which leaves no contribution margin.")
    elif cost_ratio > 0.8:
        warnings.append(f"Variable cost ratios add up to {cost_ratio:.2%}; contribution margin is very thin.")

    if project.daily_customers * project.conversion_rate < 1.0:
        warnings.append("Expected in-store conversions per day are below 1; check customer flow and conversion rate.")

    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")

    for field_name, (low, high) in INDUSTRY_BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            warnings.append(
                f"{field_name} = {value:.2%} is outside the industry benchmark range "
                f"[{low:.0%}, {high:.0%}]."
            )

    return errors, warnings
