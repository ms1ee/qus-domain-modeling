"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

from typing import List, Tuple

from .project_models import Project

RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (5.0, 300.0),
    "daily_customers": (10.0, 5000.0),
    "conversion_rate": (0.05, 0.55),
    "ingredient_cost_ratio": (0.10, 0.60),
    "packaging_cost_ratio": (0.0, 0.15),
    "monthly_rent": (0.0, 500000.0),
    "monthly_labor_cost": (0.0, 1000000.0),
    "monthly_marketing_cost": (0.0, 300000.0),
    "commission_rate": (0.0, 0.30),
    "platform_fee_rate": (0.0, 0.25),
    "initial_investment": (0.0, 5000000.0),
    "subsidy_rate": (0.0, 0.30),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

KNOWN_CIRCLE_TYPES = ("commercial", "office", "university", "residential", "tourist", "community", "transport")

# metric -> (low, high, description)
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38, "28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "2%-6% of revenue"),
    "commission_rate": (0.0, 0.20, "0%-20% of revenue"),
    "platform_fee_rate": (0.0, 0.20, "0%-20% of revenue"),
    "conversion_rate": (0.20, 0.40, "20%-40%"),
}


def benchmark_rows(project: Project) -> List[Tuple[str, str, str, str]]:
    """Return rows of (metric, value, benchmark, status)."""
    rows = []
    for metric, (low, high, text) in BENCHMARKS.items():
        value = float(getattr(project, metric))
        if value < low:
            status = "Below benchmark"
        elif value > high:
            status = "Above benchmark"
        else:
            status = "Within benchmark"
        rows.append((metric, f"{value:.2%}", text, status))
    return rows


def validate_project(project: Project) -> dict:
    """Return {"errors": [...], "warnings": [...]}. Errors make a project unusable."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGES.items():
        value = getattr(project, field_name)
        if not isinstance(value, (int, float)) or not (low <= value <= high):
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}].")

    categories = project.categories or {}
    if not categories:
        errors.append("At least one category is required.")
    else:
        for cname, ratio in categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{cname}' ratio {ratio} must be between 0 and 1.")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.02:
            errors.append(f"Category ratios sum to {total:.3f}, they must sum to 1.")
        if len(categories) != 3:
            warnings.append("Three-level category structure is recommended.")

    variable_ratio = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        errors.append(f"Variable cost ratio {variable_ratio:.0%} leaves no contribution margin.")
    elif variable_ratio > 0.75:
        warnings.append(f"Variable cost ratio {variable_ratio:.0%} is very high.")

    circle = (project.business_circle_type or "").lower()
    if not any(key in circle for key in KNOWN_CIRCLE_TYPES):
        warnings.append(f"Business circle type '{project.business_circle_type}' is not a standard type.")

    if project.subsidy_rate > 0.15:
        warnings.append("Platform subsidy rate above 15% is unusually high.")

    for metric, value, bench, status in benchmark_rows(project):
        if status != "Within benchmark":
            warnings.append(f"{metric} = {value} is {status.lower()} ({bench}).")

    return {"errors": errors, "warnings": warnings}
