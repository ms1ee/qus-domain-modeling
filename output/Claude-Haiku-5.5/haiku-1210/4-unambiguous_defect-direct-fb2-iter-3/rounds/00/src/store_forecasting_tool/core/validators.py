"""Range checks, logical consistency checks and benchmark comparison."""

from __future__ import annotations

import math
import re

from ..analysis.assumptions import BENCHMARKS
from .project_models import Project

NAME_PATTERN = re.compile(r"^[\w \-]+$")
CATEGORY_TOLERANCE = 0.01
THIN_MARGIN_THRESHOLD = 0.80

RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "initial_investment": (0.0, 1_000_000_000.0),
}

BENCHMARK_CHECKED_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def benchmark_status(key: str, value: float) -> str:
    """Return 'below', 'within' or 'above' the industry benchmark range."""
    low, high = BENCHMARKS[key]
    if value < low:
        return "below"
    if value > high:
        return "above"
    return "within"


def _check_range(field_name: str, value: float, errors: list[str]) -> None:
    low, high = RANGES[field_name]
    if not math.isfinite(value) or value < low or value > high:
        errors.append(
            f"{field_name} = {value} is outside the valid range [{low:g}, {high:g}]"
        )


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    elif not NAME_PATTERN.match(project.name):
        errors.append(
            "Project name may only contain letters, digits, spaces, '_' and '-'."
        )

    if not project.city:
        warnings.append("City is empty.")
    if not project.area:
        warnings.append("Region (area) is empty.")

    for field_name in RANGES:
        _check_range(field_name, float(getattr(project, field_name)), errors)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for category, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{category}' ratio {ratio} must be within [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_TOLERANCE:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalised."
            )

    if project.ingredient_cost_ratio + project.packaging_cost_ratio >= 1:
        errors.append("Ingredient plus packaging cost ratios must be below 100%.")
    if project.commission_rate + project.platform_fee_rate >= 1:
        errors.append("Commission plus platform fee rates must be below 100%.")

    variable_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_total >= THIN_MARGIN_THRESHOLD and not errors:
        warnings.append(
            f"Variable cost ratios total {variable_total:.0%}; the contribution margin is very thin."
        )

    for key in BENCHMARK_CHECKED_FIELDS:
        value = float(getattr(project, key))
        status = benchmark_status(key, value)
        if status != "within":
            low, high = BENCHMARKS[key]
            warnings.append(
                f"{key} = {value:.1%} is {status} the benchmark range {low:.0%}-{high:.0%}."
            )

    if project.daily_customers <= 0:
        warnings.append("Daily passenger flow is zero; no orders can be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period is not meaningful.")

    return errors, warnings
