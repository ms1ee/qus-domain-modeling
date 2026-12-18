"""Range checks, logical consistency checks and industry benchmark warnings."""

from __future__ import annotations

from typing import List

from ..core.project_models import Project

KNOWN_BUSINESS_CIRCLE_TYPES = {
    "commercial street",
    "business district",
    "office",
    "university",
    "residential",
    "community",
    "transport hub",
    "tourist",
    "mall",
}

# Hard range checks: field -> (min, max). Violations are errors.
RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1_000_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 1.5),
}

# Industry-standard benchmark ranges for critical metrics: field -> (low, high, note).
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35, "food cost typically 28%-35% of price"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging typically 3%-6% of price"),
    "commission_rate": (0.10, 0.25, "delivery platform commission typically 10%-25%"),
    "platform_fee_rate": (0.00, 0.06, "platform service fee typically 0%-6%"),
    "conversion_rate": (0.20, 0.60, "in-store conversion typically 20%-60%"),
}


def validate_project(project: Project) -> List[str]:
    """Validate a project.

    Returns a list of non-fatal warnings (logical consistency and benchmark
    prompts). Raises ValueError listing every hard error if validation fails.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")
    if not project.city.strip():
        warnings.append("City is empty.")
    if not project.area.strip():
        warnings.append("Region (area) is empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        value = getattr(project, field_name)
        if not (low <= value <= high):
            errors.append(
                f"{field_name}={value} is outside the allowed range [{low}, {high}]."
            )

    if not project.categories:
        errors.append("At least one category ratio is required.")
    else:
        if any(v < 0 for v in project.categories.values()):
            errors.append("Category ratios must be non-negative.")
        total = sum(v for v in project.categories.values())
        if total <= 0:
            errors.append("Category ratios must sum to a positive value.")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2%}; they are normalized automatically."
            )

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business circle type '{project.business_circle_type}' is not a standard type; "
            "location factor 1.0 will be used."
        )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.2%} of revenue, "
            "leaving very little contribution margin."
        )
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be 0 months.")
    if project.subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")

    for field_name, (low, high, note) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{field_name} {value:.2%} is outside the industry benchmark "
                f"{low:.0%}-{high:.0%} ({note})."
            )

    if errors:
        raise ValueError(" ".join(errors))
    return warnings
