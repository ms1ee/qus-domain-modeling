"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

from typing import List, Tuple

from .project_models import Project

RANGE_RULES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (5.0, 500.0),
    "daily_customers": (1.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 5000000.0),
    "monthly_labor_cost": (0.0, 5000000.0),
    "monthly_marketing_cost": (0.0, 1000000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 50000000.0),
}

# Industry-standard reference ranges for critical metrics (fractions).
BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.06),
    "conversion_rate": (0.20, 0.45),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.06),
}

CATEGORY_SUM_TOLERANCE = 0.01
VARIABLE_COST_WARN_LIMIT = 0.85


def check_ranges(project: Project) -> List[str]:
    """Return hard errors for values outside their allowed ranges."""
    errors: List[str] = []
    for attr, (low, high) in RANGE_RULES.items():
        value = getattr(project, attr)
        if not low <= value <= high:
            errors.append(f"{attr}={value} is outside the allowed range [{low}, {high}]")
    if not project.categories:
        errors.append("at least one product category is required")
    for category, ratio in project.categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"category '{category}' ratio {ratio} must be between 0 and 1")
    if not project.name:
        errors.append("project name must not be empty")
    if not project.city:
        errors.append("city must not be empty")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency warnings."""
    warnings: List[str] = []
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"category ratios sum to {total:.3f}, expected 1.000"
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= VARIABLE_COST_WARN_LIMIT:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.2%}, leaving very little margin"
        )
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be 0")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("conversion rate is zero; no orders will be predicted")
    return warnings


def benchmark_comparison(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    messages: List[str] = []
    for attr, (low, high) in BENCHMARKS.items():
        value = getattr(project, attr)
        if value < low:
            messages.append(
                f"{attr} {value:.3f} is below the industry benchmark {low:.2f}-{high:.2f}"
            )
        elif value > high:
            messages.append(
                f"{attr} {value:.3f} is above the industry benchmark {low:.2f}-{high:.2f}"
            )
    return messages


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Run all checks. Returns (errors, warnings)."""
    errors = check_ranges(project)
    warnings = check_consistency(project) + benchmark_comparison(project)
    return errors, warnings
