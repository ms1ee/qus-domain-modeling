"""Range checks, benchmark comparison and logical consistency checks."""

from __future__ import annotations

from typing import Dict, List, Optional

from .defaults import BENCHMARKS, FIELD_LABELS, FIELD_RANGES
from .project_models import Project


def _label(field_name: str) -> str:
    return FIELD_LABELS.get(field_name, field_name)


def validate_field_range(field_name: str, value: float) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range."""
    if field_name not in FIELD_RANGES:
        return None
    low, high = FIELD_RANGES[field_name]
    if value < low or value > high:
        return (f"{_label(field_name)} must be between {low:g} and {high:g} "
                f"(got {value:g}).")
    return None


def benchmark_message(field_name: str, value: float) -> Optional[str]:
    """Return a warning if ``value`` falls outside the industry benchmark."""
    bench = BENCHMARKS.get(field_name)
    if bench is None:
        return None
    low, high = bench
    if value < low:
        return (f"Warning: {_label(field_name)} {value:g} is below the industry "
                f"benchmark {low:g}-{high:g}.")
    if value > high:
        return (f"Warning: {_label(field_name)} {value:g} is above the industry "
                f"benchmark {low:g}-{high:g}.")
    return None


def check_consistency(project: Project) -> List[str]:
    """Return logical-consistency warnings for a project."""
    warnings: List[str] = []
    categories = project.categories
    if not categories:
        warnings.append("No category composition provided.")
    else:
        if any(value < 0 for value in categories.values()):
            warnings.append("Category proportions must not be negative.")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.2f}, expected 1.00.")

    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    if variable_ratio >= 0.9:
        warnings.append(f"Variable cost ratios total {variable_ratio:.0%}; "
                        "almost no contribution margin is left.")
    if project.subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily customer exposure is zero.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be 0.")
    if project.avg_item_price > 0 and project.subsidy_rate >= 1:
        warnings.append("Subsidy rate of 100% leaves no customer price.")
    return warnings


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Validate a project. Returns ``{"errors": [...], "warnings": [...]}``."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    for field_name in FIELD_RANGES:
        message = validate_field_range(field_name, float(getattr(project, field_name)))
        if message:
            errors.append(message)
    for name, ratio in project.categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"Category '{name}' ratio {ratio:g} must be between 0 and 1.")

    for field_name in BENCHMARKS:
        message = benchmark_message(field_name, float(getattr(project, field_name)))
        if message:
            warnings.append(message)

    warnings.extend(check_consistency(project))
    return {"errors": errors, "warnings": warnings}
