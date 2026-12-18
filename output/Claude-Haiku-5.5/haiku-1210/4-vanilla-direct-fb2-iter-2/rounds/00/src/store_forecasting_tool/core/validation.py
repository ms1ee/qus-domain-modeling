"""Range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .project_models import Project

# Industry benchmark ranges: field -> (low, high, description)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "food cost is usually 28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging is usually 2%-6% of revenue"),
    "commission_rate": (0.00, 0.10, "delivery commission is usually 0%-10%"),
    "platform_fee_rate": (0.00, 0.06, "platform service fee is usually 0%-6%"),
    "conversion_rate": (0.10, 0.45, "order conversion is usually 10%-45%"),
    "subsidy_rate": (0.00, 0.10, "platform subsidy is usually 0%-10%"),
}

KNOWN_CIRCLE_KEYWORDS = (
    "commercial",
    "office",
    "residential",
    "community",
    "university",
    "campus",
    "tourist",
    "transport",
    "mixed",
)

VARIABLE_RATIO_LIMIT = 0.80


def _is_finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are range violations that
    make the project unusable; warnings are consistency prompts and benchmark
    deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    if not project.city:
        warnings.append("City is empty.")

    if not (_is_finite(project.latitude) and -90 <= project.latitude <= 90):
        errors.append("Latitude must be within [-90, 90].")
    if not (_is_finite(project.longitude) and -180 <= project.longitude <= 180):
        errors.append("Longitude must be within [-180, 180].")

    if not (_is_finite(project.avg_item_price) and 0 < project.avg_item_price <= 10000):
        errors.append("Average item price must be in (0, 10000].")
    if not (_is_finite(project.daily_customers) and 0 <= project.daily_customers <= 1_000_000):
        errors.append("Daily customers (exposure base) must be in [0, 1000000].")

    ratio_fields = (
        "conversion_rate",
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
    )
    for field_name in ratio_fields:
        value = getattr(project, field_name)
        if not (_is_finite(value) and 0 <= value <= 1):
            errors.append(f"{field_name} must be a ratio within [0, 1].")

    if not (_is_finite(project.subsidy_rate) and 0 <= project.subsidy_rate <= 0.5):
        errors.append("Platform subsidy rate must be within [0, 0.5].")
    if not (_is_finite(project.price_elasticity) and 0 <= project.price_elasticity <= 5):
        errors.append("Price elasticity coefficient must be within [0, 5].")
    if not (_is_finite(project.category_influence_factor) and 0 <= project.category_influence_factor <= 3):
        errors.append("Category influence factor must be within [0, 3].")

    for field_name in (
        "monthly_rent",
        "monthly_labor_cost",
        "monthly_marketing_cost",
        "initial_investment",
    ):
        value = getattr(project, field_name)
        if not (_is_finite(value) and value >= 0):
            errors.append(f"{field_name} must be non-negative.")

    # Category composition
    if not project.categories:
        errors.append("At least one menu category is required.")
    else:
        if any(value < 0 for value in project.categories.values()):
            errors.append("Category ratios must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.3f}; they should sum to 1.0 "
                "(they will be normalised in calculations)."
            )

    # Business circle consistency
    circle = project.business_circle_type.lower()
    if not any(keyword in circle for keyword in KNOWN_CIRCLE_KEYWORDS):
        warnings.append(
            "Business district type is not recognised; default exposure factor 1.0 will be used."
        )

    # Logical consistency between variable cost ratios
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= VARIABLE_RATIO_LIMIT:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.1%} of revenue; "
            "the store has very little contribution margin."
        )

    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append(
            "A platform subsidy is set but price elasticity is 0; the subsidy has no demand effect."
        )

    # Benchmark comparison
    for field_name, (low, high, description) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if _is_finite(value) and not (low <= value <= high):
            warnings.append(
                f"Benchmark: {field_name} = {value:.1%} is outside the industry range "
                f"{low:.0%}-{high:.0%} ({description})."
            )

    return errors, warnings


def require_valid(project: Project) -> List[str]:
    """Raise ``ValueError`` if the project has errors; return the warnings otherwise."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
