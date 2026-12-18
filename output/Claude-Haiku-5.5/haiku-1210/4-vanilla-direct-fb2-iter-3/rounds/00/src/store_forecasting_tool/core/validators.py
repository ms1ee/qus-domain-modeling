"""Input validation: range checks, logical consistency prompts and industry benchmarks."""
from __future__ import annotations

from typing import List, Tuple

from .project_models import Project
from .reference_data import INDUSTRY_BENCHMARKS, canonical_circle_type

NUMERIC_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100000000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}


def check_numeric_ranges(project: Project) -> List[str]:
    """Return error messages for numeric fields outside their allowed range."""
    errors: List[str] = []
    for field_name, (low, high) in NUMERIC_RANGES.items():
        value = getattr(project, field_name)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            errors.append(f"{field_name} must be a number")
        elif not (low <= value <= high):
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}]")
    return errors


def check_categories(categories) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for the category composition."""
    errors: List[str] = []
    warnings: List[str] = []
    if not categories:
        warnings.append("no category composition provided")
        return errors, warnings
    for name, ratio in categories.items():
        if not isinstance(ratio, (int, float)) or not 0 <= ratio <= 1:
            errors.append(f"category '{name}' ratio must be within [0, 1]")
    total = sum(v for v in categories.values() if isinstance(v, (int, float)))
    if abs(total - 1.0) > 0.01:
        warnings.append(f"category ratios sum to {total:.2%}, expected 100%")
    return errors, warnings


def consistency_warnings(project: Project) -> List[str]:
    """Logical consistency prompts (do not block the workflow)."""
    warnings: List[str] = []
    _, category_warnings = check_categories(project.categories)
    warnings.extend(category_warnings)

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            "variable cost ratios add up to >= 100% of revenue, so every order loses money"
        )
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("conversion rate is 0, so no orders will be forecast")
    if project.initial_investment == 0:
        warnings.append("initial investment is 0; payback period cannot be meaningful")
    if not str(project.city).strip() or not str(project.area).strip():
        warnings.append("city or region is missing")
    if project.business_circle_type and canonical_circle_type(project.business_circle_type) is None:
        warnings.append(
            f"unrecognised business district type '{project.business_circle_type}'; "
            "a generic profile will be used"
        )
    if project.platform_subsidy_rate > 0.2:
        warnings.append("platform subsidy rate above 20% is unusually high")
    return warnings


def benchmark_warnings(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmarks."""
    warnings: List[str] = []
    for field_name, (low, high, description) in INDUSTRY_BENCHMARKS.items():
        if not hasattr(project, field_name):
            continue
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{field_name}={value:.2%} is outside the industry benchmark "
                f"{low:.0%}-{high:.0%} ({description})"
            )
    return warnings


def validate_project(project: Project) -> List[str]:
    """Validate a project.

    Raises ValueError when hard range/format errors exist.
    Otherwise returns a list of consistency and benchmark warnings.
    """
    errors = check_numeric_ranges(project)
    if not str(project.name).strip():
        errors.append("name must not be empty")
    category_errors, _ = check_categories(project.categories)
    errors.extend(category_errors)
    if errors:
        raise ValueError("Invalid project: " + "; ".join(errors))
    return consistency_warnings(project) + benchmark_warnings(project)
