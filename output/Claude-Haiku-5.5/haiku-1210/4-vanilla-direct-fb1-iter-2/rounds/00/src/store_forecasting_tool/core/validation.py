"""Input validation: range checks, logical consistency prompts and benchmark comparison."""

from __future__ import annotations

import math

from .project_models import Project

# field -> (min, max, label)
PARAMETER_RANGES: dict[str, tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "Longitude"),
    "latitude": (-90.0, 90.0, "Latitude"),
    "avg_item_price": (5.0, 500.0, "Average item price"),
    "daily_customers": (10.0, 20000.0, "Daily customer exposure"),
    "conversion_rate": (0.01, 1.0, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.10, 0.70, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.20, "Packaging cost ratio"),
    "monthly_rent": (0.0, 1_000_000.0, "Monthly rent"),
    "monthly_labor_cost": (0.0, 2_000_000.0, "Monthly labor cost"),
    "monthly_marketing_cost": (0.0, 500_000.0, "Monthly marketing cost"),
    "commission_rate": (0.0, 0.40, "Platform commission rate"),
    "platform_fee_rate": (0.0, 0.10, "Platform fee rate"),
    "initial_investment": (0.0, 10_000_000.0, "Initial investment"),
    "platform_subsidy_rate": (0.0, 0.50, "Platform subsidy rate"),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient"),
    "category_influence_factor": (0.1, 3.0, "Category influence factor"),
}

# Industry-standard benchmark bands used for advisory comparison.
BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "Packaging cost ratio"),
    "commission_rate": (0.10, 0.20, "Platform commission rate"),
    "platform_fee_rate": (0.002, 0.02, "Platform fee rate"),
    "conversion_rate": (0.30, 0.60, "In-store conversion rate"),
    "avg_item_price": (20.0, 60.0, "Average item price"),
    "platform_subsidy_rate": (0.03, 0.10, "Platform subsidy rate"),
}

KNOWN_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "campus",
    "tourist",
    "transport hub",
    "mixed",
)


def validate_project(project: Project) -> dict[str, list[str]]:
    """Validate a project.

    Returns a dictionary with three lists:
      - "errors": values that must be fixed before forecasting is trustworthy
      - "warnings": logical consistency prompts
      - "benchmarks": comparisons against industry benchmark values
    """
    result: dict[str, list[str]] = {"errors": [], "warnings": [], "benchmarks": []}

    if not str(project.name or "").strip():
        result["errors"].append("Project name must not be empty.")

    for field_name, (low, high, label) in PARAMETER_RANGES.items():
        raw = getattr(project, field_name, None)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            result["errors"].append(f"{label} is not a number: {raw!r}.")
            continue
        if not math.isfinite(value):
            result["errors"].append(f"{label} must be a finite number.")
        elif not (low <= value <= high):
            result["errors"].append(
                f"{label} = {value} is outside the allowed range [{low}, {high}]."
            )

    for field_name, (low, high, label) in BENCHMARKS.items():
        try:
            value = float(getattr(project, field_name))
        except (TypeError, ValueError):
            continue
        if value < low:
            result["benchmarks"].append(
                f"{label} {value:.3f} is below the industry benchmark {low}-{high}."
            )
        elif value > high:
            result["benchmarks"].append(
                f"{label} {value:.3f} is above the industry benchmark {low}-{high}."
            )
        else:
            result["benchmarks"].append(
                f"{label} {value:.3f} is within the industry benchmark {low}-{high}."
            )

    categories = project.categories or {}
    if not categories:
        result["errors"].append("At least one menu category must be defined.")
    else:
        if any(float(v) < 0 for v in categories.values()):
            result["errors"].append("Category ratios must not be negative.")
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            result["warnings"].append(
                f"Category ratios sum to {total:.3f}, not 1.0; they will be normalised."
            )

    if project.business_circle_type.strip().lower() not in KNOWN_CIRCLE_TYPES and not any(
        known in project.business_circle_type.strip().lower() for known in KNOWN_CIRCLE_TYPES
    ):
        result["warnings"].append(
            f"Unrecognised business district type '{project.business_circle_type}'; "
            "location factor 1.0 will be used."
        )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        result["warnings"].append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; "
            "almost no contribution margin remains."
        )
    if project.conversion_rate > 0.8:
        result["warnings"].append("In-store conversion rate above 80% is unusually high.")
    if project.initial_investment <= 0:
        result["warnings"].append(
            "Initial investment is zero; payback period will be reported as 0."
        )
    if project.monthly_rent + project.monthly_labor_cost > 0 and project.daily_customers < 50:
        result["warnings"].append(
            "Very low daily customer exposure for the fixed cost base; check traffic input."
        )

    return result
