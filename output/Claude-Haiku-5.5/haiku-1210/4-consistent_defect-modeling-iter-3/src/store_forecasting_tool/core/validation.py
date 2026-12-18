"""Input validation, logical consistency checks and industry benchmarks."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .project_models import Project

# Industry benchmark values for critical metrics. Keys that match Project
# attributes are used for benchmark warnings; the *_to_revenue_ratio keys are
# derived metrics checked by the cost analyzer.
BENCHMARKS: Dict[str, Dict[str, float | str]] = {
    "ingredient_cost_ratio": {"label": "Ingredient cost ratio", "benchmark": 0.32, "min": 0.25, "max": 0.38},
    "packaging_cost_ratio": {"label": "Packaging cost ratio", "benchmark": 0.04, "min": 0.02, "max": 0.07},
    "conversion_rate": {"label": "In-store conversion rate", "benchmark": 0.30, "min": 0.15, "max": 0.50},
    "commission_rate": {"label": "Platform commission rate", "benchmark": 0.18, "min": 0.10, "max": 0.25},
    "platform_fee_rate": {"label": "Platform service fee rate", "benchmark": 0.06, "min": 0.03, "max": 0.10},
    "platform_subsidy_rate": {"label": "Platform subsidy rate", "benchmark": 0.05, "min": 0.00, "max": 0.15},
    "price_elasticity": {"label": "Price elasticity coefficient", "benchmark": 1.5, "min": 0.8, "max": 2.5},
    "rent_to_revenue_ratio": {"label": "Rent-to-revenue ratio", "benchmark": 0.10, "min": 0.06, "max": 0.15},
    "labor_to_revenue_ratio": {"label": "Labour-to-revenue ratio", "benchmark": 0.28, "min": 0.20, "max": 0.35},
    "marketing_to_revenue_ratio": {"label": "Marketing-to-revenue ratio", "benchmark": 0.04, "min": 0.02, "max": 0.06},
}

PROJECT_BENCHMARK_METRICS: List[str] = [
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "conversion_rate",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
    "price_elasticity",
]

# Allowed ranges for numeric inputs (used for range checks and prompts).
VALUE_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 0.6),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1_000_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}


def check_value_range(name: str, value: object) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    if name not in VALUE_RANGES:
        return None
    low, high = VALUE_RANGES[name]
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return f"{name} must be a number."
    if not math.isfinite(number):
        return f"{name} must be a finite number."
    if number < low or number > high:
        return f"{name} must be between {low:g} and {high:g} (got {number:g})."
    return None


def check_benchmarks(project: Project) -> List[str]:
    """Compare key metrics with industry benchmark ranges and return warnings."""
    warnings: List[str] = []
    for metric in PROJECT_BENCHMARK_METRICS:
        value = float(getattr(project, metric))
        bench = BENCHMARKS[metric]
        if value < float(bench["min"]) or value > float(bench["max"]):
            warnings.append(
                f"{bench['label']} is {value:.4g}, outside the industry range "
                f"{float(bench['min']):.4g}-{float(bench['max']):.4g} "
                f"(benchmark {float(bench['benchmark']):.4g})."
            )
    return warnings


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns ``(errors, warnings)``."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")

    for field in VALUE_RANGES:
        problem = check_value_range(field, getattr(project, field))
        if problem:
            errors.append(problem)

    if project.categories:
        for category, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{category}' proportion must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions sum to {total:.2f}; they must sum to 1.00.")
    else:
        warnings.append("No category composition given; category match will be conservative.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1:
        errors.append(
            "Variable cost ratios (ingredients + packaging + commission + platform fee) "
            "must total less than 100% of revenue."
        )

    for threshold, rate in project.cost_tiers:
        if threshold < 0 or not 0 <= rate < 1:
            errors.append(f"Cost tier ({threshold:g}, {rate:g}) is out of range.")

    if project.daily_customers == 0:
        warnings.append("Daily customer traffic is zero; forecast order volume will be zero.")
    if project.latitude == 0 and project.longitude == 0:
        warnings.append("Coordinates are (0, 0); please confirm the store location.")
    if project.platform_subsidy_rate > 0.3:
        warnings.append("A platform subsidy above 30% is unusually high and may erode margins.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero.")

    warnings.extend(check_benchmarks(project))
    return errors, warnings
