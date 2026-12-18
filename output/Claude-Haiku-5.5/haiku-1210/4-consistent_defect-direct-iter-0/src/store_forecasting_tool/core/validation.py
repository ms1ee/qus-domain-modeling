"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Optional

from .project_models import Project

DAYS_PER_MONTH = 30

KNOWN_CIRCLE_TYPES = (
    "commercial",
    "office",
    "university",
    "residential",
    "tourist",
    "community",
    "mixed",
)

# Hard range limits (low, high) used for validation and interactive prompts.
RANGES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (1.0, 20000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 0.9),
    "packaging_cost_ratio": (0.0, 0.3),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.3),
    "initial_investment": (0.0, 100_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 1.5),
}

# Industry benchmark ranges: field -> (low, high, note).
BENCHMARKS: Dict[str, tuple] = {
    "ingredient_cost_ratio": (0.25, 0.35, "ingredients usually 25%-35% of revenue"),
    "packaging_cost_ratio": (0.03, 0.08, "packaging usually 3%-8% of revenue"),
    "commission_rate": (0.10, 0.25, "platform commission usually 10%-25%"),
    "platform_fee_rate": (0.00, 0.06, "payment/platform fee usually 0%-6%"),
    "conversion_rate": (0.20, 0.60, "in-store conversion usually 20%-60%"),
    "subsidy_rate": (0.00, 0.10, "platform subsidies usually 0%-10%"),
    "price_elasticity": (0.5, 2.5, "food delivery elasticity usually 0.5-2.5"),
}

INVALID_NAME_CHARS = set('/\\:*?"<>|')


def check_range(field: str, value: float) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range."""
    if field not in RANGES:
        return None
    low, high = RANGES[field]
    if value is None or math.isnan(value) or value < low or value > high:
        return f"{field} must be between {low:g} and {high:g} (got {value})."
    return None


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Validate a project.

    Returns a dictionary with two lists: ``errors`` (blocking problems) and
    ``warnings`` (benchmark deviations and logical consistency prompts).
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")
    elif any(ch in INVALID_NAME_CHARS for ch in project.name):
        errors.append("Project name must not contain any of / \\ : * ? \" < > |.")

    for field in RANGES:
        problem = check_range(field, float(getattr(project, field)))
        if problem:
            errors.append(problem)

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for cat_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{cat_name}' ratio must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}; they are normalised for forecasting."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios add up to 100% or more of revenue; no contribution is possible."
        )

    circle = project.business_circle_type.strip().lower()
    if circle not in KNOWN_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(KNOWN_CIRCLE_TYPES)}); a neutral location factor will be used."
        )

    for field, (low, high, note) in BENCHMARKS.items():
        value = float(getattr(project, field))
        if value < low or value > high:
            warnings.append(
                f"{field} = {value:.2f} is outside the benchmark {low:.2f}-{high:.2f} ({note})."
            )

    if project.latitude == 0.0 and project.longitude == 0.0:
        warnings.append("Coordinates are (0, 0); please check the physical location.")

    rough_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if rough_revenue < fixed_costs:
        warnings.append(
            "Rough monthly revenue estimate is below fixed monthly costs (rent, labor, marketing); "
            "check customer volume, conversion rate and cost inputs."
        )

    return {"errors": errors, "warnings": warnings}
