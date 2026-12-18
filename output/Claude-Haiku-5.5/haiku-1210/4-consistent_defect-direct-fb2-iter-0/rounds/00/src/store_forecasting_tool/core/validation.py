"""Input range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

from .project_models import Project

NAME_PATTERN = re.compile(r"^[\w\- ]+$")
CATEGORY_TOLERANCE = 0.01

RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (5.0, 500.0),
    "daily_customers": (10.0, 50000.0),
    "conversion_rate": (0.01, 1.0),
    "ingredient_cost_ratio": (0.10, 0.60),
    "packaging_cost_ratio": (0.0, 0.20),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 1_000_000.0),
    "monthly_marketing_cost": (0.0, 500_000.0),
    "commission_rate": (0.0, 0.30),
    "platform_fee_rate": (0.0, 0.30),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.50),
    "price_elasticity": (0.1, 5.0),
    "category_influence_factor": (0.5, 1.5),
}

BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "28%-38% of item price"),
    "packaging_cost_ratio": (0.02, 0.06, "2%-6% of item price"),
    "conversion_rate": (0.30, 0.60, "30%-60% order conversion"),
    "commission_rate": (0.00, 0.10, "0%-10% for direct orders"),
    "platform_fee_rate": (0.05, 0.20, "5%-20% for delivery platforms"),
    "platform_subsidy_rate": (0.00, 0.10, "0%-10% of item price"),
    "price_elasticity": (1.0, 2.0, "1.0-2.0 for casual dining"),
}


def parse_number(text: str) -> float:
    """Parse a numeric string. Accepts thousands separators and a trailing '%'."""
    cleaned = str(text).replace(",", "").strip()
    if cleaned.endswith("%"):
        return float(cleaned[:-1]) / 100.0
    return float(cleaned)


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for the project."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name or not NAME_PATTERN.match(project.name):
        errors.append("Project name must contain only letters, digits, spaces, '_' or '-'.")
    for label, value in (
        ("city", project.city),
        ("area", project.area),
        ("business_circle_type", project.business_circle_type),
    ):
        if not value:
            errors.append(f"{label} is required.")

    for field_name, (low, high) in RANGES.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            errors.append(
                f"{field_name} = {value:g} is outside the allowed range [{low:g}, {high:g}]."
            )

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for name, share in project.categories.items():
            if not (0.0 <= share <= 1.0):
                errors.append(f"Category '{name}' share {share:g} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_TOLERANCE:
            errors.append(f"Category shares total {total:.1%}; they must total 100%.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Ingredient, packaging, commission and platform fee ratios add up to "
            f"{variable_ratio:.1%} of price, which leaves no margin."
        )
    elif variable_ratio >= 0.7:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.1%} of price; margins will be thin."
        )

    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")
    if project.conversion_rate > 0 and project.daily_customers * project.conversion_rate < 1:
        warnings.append("Expected daily orders are below one; check the customer inputs.")
    if project.monthly_rent > 0 and project.initial_investment == 0:
        warnings.append("Initial investment is zero although the store pays rent; verify.")

    for field_name, (low, high, description) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            warnings.append(
                f"{field_name} = {value:g} is outside the industry benchmark ({description})."
            )

    return errors, warnings
