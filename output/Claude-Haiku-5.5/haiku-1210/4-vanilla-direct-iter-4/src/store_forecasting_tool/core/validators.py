"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .project_models import Project

NUMERIC_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (1.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.1, 3.0),
    "operating_days": (1.0, 31.0),
}

# Reference industry benchmarks: (low, high, description).
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.35, "food cost usually 28%-35% of menu price"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging usually 3%-6% of menu price"),
    "commission_rate": (0.05, 0.20, "platform commission usually 5%-20%"),
    "platform_fee_rate": (0.00, 0.08, "platform service fee usually 0%-8%"),
    "conversion_rate": (0.10, 0.30, "in-store conversion usually 10%-30%"),
    "platform_subsidy_rate": (0.00, 0.10, "platform subsidies usually 0%-10%"),
}

_INVALID_NAME_CHARS = set('\\/:*?"<>|')


def check_structure(project: Project) -> List[str]:
    """Structural checks: names and category composition."""
    errors: List[str] = []
    if not project.name:
        errors.append("project name must not be empty")
    elif any(ch in _INVALID_NAME_CHARS for ch in project.name):
        errors.append("project name must not contain any of \\ / : * ? \" < > |")
    if not project.categories:
        errors.append("at least one category is required")
    else:
        for name, ratio in project.categories.items():
            if not math.isfinite(ratio) or not 0.0 <= ratio <= 1.0:
                errors.append(f"category '{name}' ratio {ratio:g} must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"category proportions sum to {total:.3f}; they must sum to 1.0")
    return errors


def check_ranges(project: Project) -> List[str]:
    """Range checks for all numeric inputs."""
    errors: List[str] = []
    for field, (low, high) in NUMERIC_RANGES.items():
        value = getattr(project, field)
        if not isinstance(value, (int, float)) or not math.isfinite(value):
            errors.append(f"{field} must be a finite number")
        elif not low <= value <= high:
            errors.append(f"{field} = {value:g} is outside the allowed range [{low:g}, {high:g}]")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Logical consistency prompts (warnings, not errors)."""
    warnings: List[str] = []
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.80:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.0%}, leaving less than 20% "
            "contribution before fixed costs; check the inputs"
        )
    if project.ingredient_cost_ratio < 0.15 and project.ingredient_cost_ratio > 0:
        warnings.append("ingredient cost ratio below 15% is unusually low for a restaurant")
    if project.monthly_rent == 0 and project.monthly_labor_cost == 0:
        warnings.append("rent and labor costs are both zero; fixed costs may be missing")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be zero")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("coordinates are (0, 0); they are probably placeholder values")
    if project.platform_subsidy_rate > 0.15:
        warnings.append("platform subsidy above 15% is aggressive; margin risk is high")
    return warnings


def check_benchmarks(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    warnings: List[str] = []
    for field, (low, high, description) in BENCHMARKS.items():
        value = getattr(project, field)
        if not low <= value <= high:
            warnings.append(
                f"{field} = {value:.1%} is outside the benchmark range "
                f"{low:.0%}-{high:.0%} ({description})"
            )
    return warnings


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return ``(errors, warnings)`` for a project."""
    errors = check_structure(project) + check_ranges(project)
    warnings = check_consistency(project) + check_benchmarks(project)
    return errors, warnings
