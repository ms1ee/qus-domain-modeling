"""Input validation: range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .project_models import Project

MONTH_DAYS = 30

# field -> (min, max, label)
RANGE_RULES: Dict[str, Tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "Longitude"),
    "latitude": (-90.0, 90.0, "Latitude"),
    "avg_item_price": (0.01, 1000.0, "Average item price"),
    "daily_customers": (0.0, 100000.0, "Daily customer flow"),
    "conversion_rate": (0.0, 1.0, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.5, "Packaging cost ratio"),
    "monthly_rent": (0.0, 10_000_000.0, "Monthly rent"),
    "monthly_labor_cost": (0.0, 100_000_000.0, "Monthly labor cost"),
    "monthly_marketing_cost": (0.0, 10_000_000.0, "Monthly marketing cost"),
    "commission_rate": (0.0, 0.5, "Commission rate"),
    "platform_fee_rate": (0.0, 0.5, "Platform fee rate"),
    "initial_investment": (0.0, 1_000_000_000.0, "Initial investment"),
}

# Industry-standard benchmark ranges for critical ratio metrics: field -> (low, high, label)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.20, 0.45, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.35, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "Packaging cost ratio"),
    "commission_rate": (0.05, 0.18, "Commission rate"),
    "platform_fee_rate": (0.03, 0.10, "Platform fee rate"),
}

# cost item -> (low, high, label) as a share of estimated monthly revenue
SHARE_BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "monthly_labor_cost": (0.20, 0.25, "Labor cost share of revenue"),
    "monthly_rent": (0.05, 0.12, "Rent share of revenue"),
}


def estimated_monthly_revenue(project: Project) -> float:
    """Rough monthly revenue estimate used for consistency checks."""
    return (
        float(project.daily_customers)
        * float(project.conversion_rate)
        * float(project.avg_item_price)
        * MONTH_DAYS
    )


def _is_number(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors make the project invalid;
    warnings are logical consistency prompts and benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field, (lo, hi, label) in RANGE_RULES.items():
        value = getattr(project, field)
        if not _is_number(value):
            errors.append(f"{label} must be a number.")
            continue
        if not lo <= float(value) <= hi:
            errors.append(f"{label} {value} is outside the allowed range [{lo}, {hi}].")

    if not project.categories:
        errors.append("At least one menu category is required.")
    elif any(float(v) < 0 for v in project.categories.values()):
        errors.append("Category ratios must not be negative.")
    else:
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.2f}, expected 1.00.")

    for label_field in ("city", "area", "business_circle_type"):
        if not str(getattr(project, label_field)).strip():
            warnings.append(f"{label_field} is empty.")

    if float(project.longitude) == 0.0 and float(project.latitude) == 0.0:
        warnings.append("Coordinates are (0, 0); please confirm the physical location.")

    variable_rate = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_rate >= 1.0:
        warnings.append(
            f"Variable cost ratios total {variable_rate:.0%}, leaving no contribution margin."
        )

    revenue = estimated_monthly_revenue(project)
    if revenue > 0:
        fixed_total = (
            float(project.monthly_rent)
            + float(project.monthly_labor_cost)
            + float(project.monthly_marketing_cost)
        )
        if fixed_total > revenue * (1 - variable_rate) and variable_rate < 1.0:
            warnings.append(
                "Fixed costs exceed the estimated contribution; the store is likely unprofitable."
            )

    warnings.extend(check_benchmarks(project))
    return errors, warnings


def check_benchmarks(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    messages: List[str] = []
    for field, (lo, hi, label) in BENCHMARKS.items():
        value = float(getattr(project, field))
        if value < lo or value > hi:
            messages.append(
                f"{label} {value:.1%} is outside the industry benchmark {lo:.0%}-{hi:.0%}."
            )
    revenue = estimated_monthly_revenue(project)
    if revenue > 0:
        for field, (lo, hi, label) in SHARE_BENCHMARKS.items():
            share = float(getattr(project, field)) / revenue
            if share < lo or share > hi:
                messages.append(
                    f"{label} {share:.1%} is outside the benchmark {lo:.0%}-{hi:.0%}."
                )
    return messages


def ensure_valid(project: Project) -> None:
    """Raise ``ValueError`` listing all hard errors of the project."""
    errors, _ = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
