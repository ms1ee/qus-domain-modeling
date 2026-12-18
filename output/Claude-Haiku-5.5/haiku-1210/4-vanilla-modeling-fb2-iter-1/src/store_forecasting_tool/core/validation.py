"""Range checks, logical consistency checks, and benchmark warnings."""

from __future__ import annotations

import math
import re
from typing import List, Tuple

from .benchmarks import get_benchmark, meets_benchmark
from .project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)

RATIO_LIMITS = (
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
)
MONEY_LIMITS = (
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
)
MAX_MONEY = 1e9
_INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project."""
    errors: List[str] = []
    warnings: List[str] = []

    def in_range(label: str, value, low: float, high: float) -> None:
        if not _is_finite_number(value) or value < low or value > high:
            errors.append(f"{label} must be between {low:g} and {high:g} (current: {value})")

    if not project.name:
        errors.append("Project name must not be empty.")
    elif _INVALID_NAME_CHARS.search(project.name):
        errors.append('Project name must not contain any of \\ / : * ? " < > |')

    for label, text in (
        ("City", project.city),
        ("Area (region)", project.area),
        ("Business circle type", project.business_circle_type),
    ):
        if not str(text).strip():
            errors.append(f"{label} must not be empty.")

    in_range("Longitude", project.longitude, -180.0, 180.0)
    in_range("Latitude", project.latitude, -90.0, 90.0)
    in_range("Average item price", project.avg_item_price, 0.01, 1000.0)
    in_range("Daily customers", project.daily_customers, 0.0, 100000.0)
    in_range("Conversion rate", project.conversion_rate, 0.0, 1.0)
    for label, attr in RATIO_LIMITS:
        in_range(label, getattr(project, attr), 0.0, 0.95)
    for label, attr in MONEY_LIMITS:
        in_range(label, getattr(project, attr), 0.0, MAX_MONEY)

    subsidy = getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
    elasticity = getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY)
    influence = getattr(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
    in_range("Platform subsidy rate", subsidy, 0.0, 0.5)
    in_range("Price elasticity coefficient", elasticity, 0.0, 10.0)
    in_range("Category influence factor", influence, 0.0, 5.0)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for cat_name, ratio in project.categories.items():
            in_range(f"Category '{cat_name}' proportion", ratio, 0.0, 1.0)
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions must sum to 100% (current: {total:.1%}).")

    variable_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_sum >= 1.0:
        errors.append(
            f"Variable cost ratios add up to {variable_sum:.1%}, which must stay below 100%."
        )

    if project.daily_customers == 0:
        warnings.append("Daily customers is zero: the forecast order volume will be zero.")
    if project.conversion_rate > 0.8:
        warnings.append(f"Conversion rate {project.conversion_rate:.1%} is unusually high.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero: payback period will be reported as 0 months.")
    if project.monthly_rent > 0 and project.daily_customers == 0:
        warnings.append("Monthly rent is set but there is no customer traffic (logical inconsistency).")

    benchmark_checks = (
        ("ingredient_cost_ratio", project.ingredient_cost_ratio),
        ("packaging_cost_ratio", project.packaging_cost_ratio),
        ("platform_fee_rate", project.platform_fee_rate),
        ("conversion_rate", project.conversion_rate),
    )
    for metric, value in benchmark_checks:
        if meets_benchmark(metric, value) is False:
            bench = get_benchmark(metric)
            warnings.append(
                f"{metric} = {value:.1%} is outside the industry benchmark "
                f"({bench.benchmarkValue:.1%}, {bench.industry})."
            )

    return errors, warnings
