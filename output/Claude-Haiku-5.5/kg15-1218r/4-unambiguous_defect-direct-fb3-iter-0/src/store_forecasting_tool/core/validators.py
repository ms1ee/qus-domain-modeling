"""Range checks, logical consistency checks and industry benchmark comparison."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .project_models import Project

FIELD_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 200000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
}

# (low, high, label) industry-standard benchmark ranges for critical metrics
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.15, 0.45, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.28, 0.38, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.06, "Packaging cost ratio"),
    "commission_rate": (0.03, 0.10, "Commission rate"),
    "platform_fee_rate": (0.00, 0.06, "Platform fee rate"),
}


def validate_ranges(project: Project) -> List[str]:
    """Return error messages for values outside allowed ranges."""
    errors: List[str] = []
    for field_name, (low, high) in FIELD_RANGES.items():
        value = getattr(project, field_name)
        if value is None or not math.isfinite(float(value)):
            errors.append(f"{field_name} must be a finite number.")
        elif not (low <= float(value) <= high):
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}].")
    if not project.name.strip():
        errors.append("Project name must not be empty.")
    if not project.city.strip():
        errors.append("City must not be empty.")
    if not project.area.strip():
        errors.append("Area (region) must not be empty.")
    for cat, ratio in project.categories.items():
        if ratio < 0:
            errors.append(f"Category '{cat}' has a negative ratio.")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency warnings."""
    warnings: List[str] = []
    if not project.categories:
        warnings.append("No category composition provided.")
    else:
        total = sum(v for v in project.categories.values() if v > 0)
        if abs(total - 1.0) > 0.02:
            warnings.append(
                f"Category ratios sum to {total:.2f}; they will be normalized to 1.00 in forecasting."
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratio is {variable_ratio:.0%} of revenue; the store is unlikely to be profitable."
        )
    if project.conversion_rate > 0.6:
        warnings.append("In-store conversion rate above 60% is unusually high.")
    if project.longitude == 0.0 and project.latitude == 0.0:
        warnings.append("Coordinates are (0, 0); please confirm the physical location.")
    if project.initial_investment == 0.0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    return warnings


def benchmark_report(project: Project) -> List[str]:
    """Compare critical metrics against industry benchmark ranges."""
    lines: List[str] = []
    for field_name, (low, high, label) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low:
            status = "below"
        elif value > high:
            status = "above"
        else:
            status = "within"
        lines.append(
            f"{label}: {value:.1%} is {status} the benchmark range {low:.0%}-{high:.0%}."
        )
    return lines


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Run all checks and return a dict with errors, warnings and benchmarks."""
    return {
        "errors": validate_ranges(project),
        "warnings": check_consistency(project),
        "benchmarks": benchmark_report(project),
    }
