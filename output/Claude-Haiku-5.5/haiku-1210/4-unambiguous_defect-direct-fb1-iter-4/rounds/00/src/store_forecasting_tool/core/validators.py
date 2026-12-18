"""Range checks, logical consistency checks and industry benchmark values."""
from __future__ import annotations

import math

from .project_models import Project

# Hard limits: values outside these ranges are rejected.
RANGE_RULES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.5, 1000.0),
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
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

# Industry benchmark ranges for critical metrics: (low, high, note).
BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "food cost is typically 28%-38% of revenue"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging is typically 2%-6% of revenue"),
    "conversion_rate": (0.05, 0.30, "exposure-to-visit conversion typically 5%-30%"),
    "commission_rate": (0.0, 0.20, "platform commission typically up to 20%"),
    "platform_fee_rate": (0.0, 0.08, "payment/platform fees typically up to 8%"),
    "subsidy_rate": (0.0, 0.20, "platform subsidies typically 0%-20% of price"),
    "price_elasticity": (0.8, 2.5, "food delivery price elasticity typically 0.8-2.5"),
}

# Operational ratios evaluated against monthly revenue during analysis.
OPERATIONAL_BENCHMARKS: dict[str, tuple[float, float]] = {
    "labor_ratio": (0.18, 0.30),
    "rent_ratio": (0.05, 0.12),
    "marketing_ratio": (0.02, 0.06),
    "delivery_ratio": (0.0, 0.25),
}


def check_range(field_name: str, value: float, low: float, high: float) -> str | None:
    """Return an error message if ``value`` is missing or outside ``[low, high]``."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return f"{field_name} is missing"
    if not (low <= value <= high):
        return f"{field_name}={value} is outside the allowed range [{low}, {high}]"
    return None


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``. Errors make the project unusable; warnings flag
    logical inconsistencies or deviations from industry benchmarks.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name.strip():
        errors.append("name must not be empty")

    for field_name, (low, high) in RANGE_RULES.items():
        message = check_range(field_name, getattr(project, field_name), low, high)
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("categories must not be empty")
    else:
        for cat, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"category '{cat}' ratio {ratio} must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"category ratios sum to {total:.3f}, expected 1.000")

    cost_ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_ratio_sum >= 1.0:
        errors.append(
            "variable cost ratios (ingredient + packaging + commission + platform fee) "
            "reach 100% or more of revenue; the store cannot be profitable"
        )

    for field_name, (low, high, note) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{field_name}={value:.3f} is outside the industry benchmark {low}-{high} ({note})"
            )

    if project.avg_item_price < 10:
        warnings.append("average item price is unusually low for a chain restaurant")
    if project.daily_customers == 0:
        warnings.append("daily exposed customers is zero; no orders can be forecast")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0")
    if not project.business_circle_type.strip():
        warnings.append("business district type is empty; a neutral location factor is used")
    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("subsidy is set but price elasticity is zero; subsidy has no demand effect")

    return errors, warnings


def describe_benchmarks() -> list[str]:
    """Return human-readable lines describing the industry benchmarks."""
    lines = [f"{name}: {low:.2f} - {high:.2f} ({note})" for name, (low, high, note) in BENCHMARKS.items()]
    lines += [
        f"{name}: {low:.2f} - {high:.2f} of monthly revenue"
        for name, (low, high) in OPERATIONAL_BENCHMARKS.items()
    ]
    return lines
