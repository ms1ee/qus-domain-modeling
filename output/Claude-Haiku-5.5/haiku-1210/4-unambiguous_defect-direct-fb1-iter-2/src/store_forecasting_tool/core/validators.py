"""Range checks, logical consistency checks and industry benchmark comparisons."""
from __future__ import annotations

import math
from typing import List, Optional, Tuple

from .project_models import Project

BUSINESS_CIRCLE_TYPES = (
    "office",
    "residential",
    "university",
    "tourist",
    "commercial",
    "mall",
    "transport hub",
    "community",
)

# Hard range limits (errors when violated).
VALUE_RANGES = {
    "avg_item_price": (5.0, 500.0),
    "daily_customers": (0.0, 50000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 2_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 50_000_000.0),
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
}

# Industry benchmarks (warnings when outside the typical range).
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38, "28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "2%-6% of revenue"),
    "conversion_rate": (0.30, 0.70, "30%-70%"),
    "commission_rate": (0.0, 0.20, "0%-20%"),
    "platform_fee_rate": (0.0, 0.10, "0%-10%"),
}

FIELD_LABELS = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customers",
    "conversion_rate": "Conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
    "longitude": "Longitude",
    "latitude": "Latitude",
}


def validate_field(field: str, value: float) -> Optional[str]:
    """Return an error message if a single value is outside its allowed range."""
    if field not in VALUE_RANGES:
        return None
    lo, hi = VALUE_RANGES[field]
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return f"{FIELD_LABELS.get(field, field)} must be a number."
    if not (lo <= value <= hi):
        return f"{FIELD_LABELS.get(field, field)} must be within [{lo:g}, {hi:g}]."
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name or not project.name.strip():
        errors.append("Project name must not be empty.")

    # Range checks
    for field, (lo, hi) in VALUE_RANGES.items():
        value = getattr(project, field)
        if value is None or not (lo <= value <= hi):
            errors.append(f"{field} = {value} is outside the allowed range [{lo:g}, {hi:g}].")

    # Category composition
    if not project.categories:
        warnings.append("No category composition given; a neutral category match score will be used.")
    else:
        for name, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{name}' ratio {ratio} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.1%}, expected 100%.")

    # Business district type
    circle = (project.business_circle_type or "").strip().lower()
    if not any(keyword in circle for keyword in BUSINESS_CIRCLE_TYPES):
        warnings.append(
            "Business district type is not a recognised type ("
            + ", ".join(BUSINESS_CIRCLE_TYPES) + ")."
        )

    # Industry benchmarks
    for field, (lo, hi, desc) in INDUSTRY_BENCHMARKS.items():
        value = getattr(project, field)
        if value < lo or value > hi:
            warnings.append(
                f"{FIELD_LABELS.get(field, field)} = {value:.1%} is outside the industry benchmark ({desc})."
            )

    # Logical consistency
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios sum to {variable_ratio:.1%}, leaving very little contribution margin."
        )
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily customers is zero; forecast will be zero.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are (0, 0); please confirm the physical location was entered.")

    revenue_estimate = (
        project.daily_customers * project.conversion_rate * project.avg_item_price * 30
    )
    if revenue_estimate > 0 and project.monthly_rent / revenue_estimate > 0.25:
        warnings.append(
            f"Rent is {project.monthly_rent / revenue_estimate:.1%} of estimated monthly revenue (rule of thumb <= 25%)."
        )

    return errors, warnings
