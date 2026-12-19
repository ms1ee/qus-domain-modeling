"""Input validation: range checks, logical consistency prompts and benchmark comparison."""

from __future__ import annotations

import math
from typing import Mapping

from ..config import CATEGORY_RATIO_TOLERANCE, INDUSTRY_BENCHMARKS

# (low, high) hard limits for every numeric project field
NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1_000_000_000.0),
    "platform_subsidy_rate": (0.0, 0.9),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

INVALID_NAME_CHARACTERS = frozenset('\\/:*?"<>|')

# Inputs compared against industry benchmarks: (field, label)
BENCHMARK_INPUTS = (
    ("conversion_rate", "Conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
)


def to_float(field: str, value) -> float:
    """Convert a raw value to a finite float or raise ValueError naming the field."""
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{field}' must be a number, got {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"'{field}' must be a finite number, got {value!r}")
    return number


def check_ranges(values: Mapping[str, float]) -> None:
    """Raise ValueError listing every field outside its allowed range."""
    problems = []
    for field, value in values.items():
        low, high = NUMERIC_RANGES[field]
        if not low <= value <= high:
            problems.append(
                f"{field} = {value:g} is outside the allowed range [{low:g}, {high:g}]"
            )
    if problems:
        raise ValueError("; ".join(problems))


def check_categories(categories: Mapping[str, float]) -> None:
    """Validate category names and proportions."""
    if not categories:
        raise ValueError("at least one category is required")
    for name, ratio in categories.items():
        if not name:
            raise ValueError("category names must not be empty")
        if not 0.0 <= ratio <= 1.0:
            raise ValueError(f"category '{name}' proportion {ratio:g} must be between 0 and 1")
    if sum(categories.values()) <= 0:
        raise ValueError("category proportions must add up to a positive value")


def check_name(name) -> None:
    """Ensure the project name is non-empty and usable as a file stem."""
    text = str(name).strip()
    if not text:
        raise ValueError("project name must not be empty")
    bad = INVALID_NAME_CHARACTERS.intersection(text)
    if bad:
        raise ValueError(f"project name contains invalid characters: {''.join(sorted(bad))}")


def consistency_warnings(project) -> list[str]:
    """Logical consistency prompts for a project (non-blocking)."""
    warnings: list[str] = []
    total = sum(project.categories.values())
    if abs(total - 1.0) > CATEGORY_RATIO_TOLERANCE:
        warnings.append(
            f"Category proportions add up to {total:.1%}, not 100%; they are normalized in the forecast."
        )
    variable = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable:.1%} of revenue, leaving almost no contribution margin."
        )
    if project.daily_customers < 20:
        warnings.append("Daily customer flow is very low; forecast reliability is limited.")
    if project.conversion_rate > 0.8:
        warnings.append("A conversion rate above 80% is unusually high; please verify the input.")
    if project.platform_subsidy_rate > 0.2:
        warnings.append(
            f"Platform subsidy rate of {project.platform_subsidy_rate:.1%} would substantially erode customer price."
        )
    if project.initial_investment == 0:
        warnings.append("No initial investment entered; the payback period will read as 0 months.")
    return warnings


def benchmark_warnings(project) -> list[str]:
    """Compare critical inputs against industry benchmark ranges."""
    warnings: list[str] = []
    for field, label in BENCHMARK_INPUTS:
        value = getattr(project, field)
        low, high = INDUSTRY_BENCHMARKS[field]
        if value < low or value > high:
            warnings.append(
                f"{label} {value:.1%} is outside the industry benchmark range {low:.0%}-{high:.0%}."
            )
    return warnings


def collect_input_warnings(project) -> list[str]:
    """All non-blocking warnings (consistency prompts plus benchmark comparisons)."""
    return consistency_warnings(project) + benchmark_warnings(project)
