"""Input validation, range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math
import re
from typing import Dict, List, Optional, Tuple

# field -> (min, max, description). Ratios are fractions in 0..1.
RANGE_RULES: Dict[str, Tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "longitude in degrees"),
    "latitude": (-90.0, 90.0, "latitude in degrees"),
    "avg_item_price": (0.01, 1000.0, "average item price"),
    "daily_customers": (0.0, 100000.0, "daily customer flow (exposure)"),
    "conversion_rate": (0.0, 1.0, "in-store conversion rate (0-1)"),
    "ingredient_cost_ratio": (0.0, 1.0, "ingredient cost ratio (0-1)"),
    "packaging_cost_ratio": (0.0, 1.0, "packaging cost ratio (0-1)"),
    "monthly_rent": (0.0, 10000000.0, "monthly rent"),
    "monthly_labor_cost": (0.0, 10000000.0, "monthly labor cost"),
    "monthly_marketing_cost": (0.0, 10000000.0, "monthly marketing cost"),
    "commission_rate": (0.0, 1.0, "commission rate (0-1)"),
    "platform_fee_rate": (0.0, 1.0, "platform fee rate (0-1)"),
    "initial_investment": (0.0, 100000000.0, "initial investment"),
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

# Industry benchmark ranges: (low, high, description)
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "ingredient cost / revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost / revenue"),
    "commission_rate": (0.05, 0.20, "delivery commission / revenue"),
    "platform_fee_rate": (0.03, 0.15, "platform fee / revenue"),
    "conversion_rate": (0.05, 0.30, "in-store conversion rate"),
    "rent_ratio": (0.05, 0.12, "monthly rent / revenue"),
    "labor_ratio": (0.15, 0.30, "monthly labor / revenue"),
    "gross_profit_margin": (55.0, 75.0, "gross profit margin (%)"),
    "payback_months": (0.0, 36.0, "payback period (months)"),
}

INVALID_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')


def check_range(field: str, value: float) -> Optional[str]:
    """Return an error message if the value is outside the allowed range, else None."""
    if field not in RANGE_RULES:
        return None
    low, high, description = RANGE_RULES[field]
    if value is None or not math.isfinite(value):
        return f"{description} must be a finite number"
    if value < low or value > high:
        return f"{description} must be between {low:g} and {high:g} (got {value:g})"
    return None


def is_valid_project_name(name: str) -> bool:
    """Project names are used as file names, so path characters are not allowed."""
    return bool(name and name.strip()) and not INVALID_NAME_CHARS.search(name)


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not is_valid_project_name(project.name):
        errors.append("Project name is empty or contains invalid file-name characters")

    for field in RANGE_RULES:
        message = check_range(field, float(getattr(project, field)))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category proportion is required")
    else:
        for name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{name}' proportion must be within 0..1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; expected 1.00 (they are normalised in forecasts)"
            )

    cost_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_sum >= 1.0:
        errors.append(
            f"Variable cost ratios sum to {cost_sum:.2f}; they must total less than 1.00"
        )
    elif cost_sum >= 0.6:
        warnings.append(f"Variable cost ratios are high ({cost_sum:.2f} of revenue)")

    if project.daily_customers == 0:
        warnings.append("Daily customer flow is 0; no orders will be forecast")
    if project.conversion_rate > 0.5:
        warnings.append("In-store conversion rate above 50% is unusually high")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be 0")
    if project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost == 0:
        warnings.append("All fixed operating costs are 0; check the cost inputs")
    if project.subsidy_rate > 0.3:
        warnings.append("Platform subsidy rate above 30% is unusually high")
    if not project.city or not project.area or not project.business_circle_type:
        warnings.append("City, region or business district type is missing")

    warnings.extend(benchmark_warnings(project))
    return errors, warnings


def benchmark_warnings(project) -> List[str]:
    """Compare input ratios with industry benchmarks."""
    messages: List[str] = []
    for field in ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate",
                  "platform_fee_rate", "conversion_rate"):
        low, high, description = BENCHMARKS[field]
        value = float(getattr(project, field))
        if value < low or value > high:
            messages.append(
                f"{description} is {value:.2%}; industry benchmark is {low:.0%}-{high:.0%}"
            )
    return messages
