"""Input validation: range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math

from .project_models import Project

FIELD_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (5.0, 500.0),
    "daily_customers": (10.0, 100000.0),
    "conversion_rate": (0.01, 1.0),
    "ingredient_cost_ratio": (0.05, 0.70),
    "packaging_cost_ratio": (0.0, 0.20),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 5_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.30),
    "platform_fee_rate": (0.0, 0.30),
    "initial_investment": (1000.0, 1_000_000_000.0),
}

RATIO_FIELDS: tuple[str, ...] = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

# field -> (benchmark low, benchmark high, human-readable label)
INDUSTRY_BENCHMARKS: dict[str, tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.03, 0.08, "packaging cost ratio"),
    "conversion_rate": (0.15, 0.40, "in-store conversion rate"),
    "commission_rate": (0.00, 0.20, "commission rate"),
    "platform_fee_rate": (0.00, 0.20, "platform fee rate"),
    "avg_item_price": (20.0, 80.0, "average item price"),
}

KNOWN_BUSINESS_CIRCLES: tuple[str, ...] = (
    "commercial",
    "business district",
    "office",
    "university",
    "school",
    "residential",
    "tourist",
    "transport hub",
    "community",
    "mixed",
)

INVALID_NAME_CHARS = set('/\\:*?"<>|')


def validate_field(field: str, value: float) -> str | None:
    """Return an error message if ``value`` is outside the allowed range, else ``None``."""
    if field not in FIELD_RANGES:
        return None
    low, high = FIELD_RANGES[field]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field} must be a number"
    if math.isnan(number):
        return f"{field} must be a number"
    if number < low or number > high:
        return f"{field}={number:g} is outside the valid range [{low:g}, {high:g}]"
    return None


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project. Returns ``(errors, warnings)``; errors block saving/analysis."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("project name must not be empty")
    elif any(ch in INVALID_NAME_CHARS for ch in project.name):
        errors.append("project name must not contain any of / \\ : * ? \" < > |")

    for label in ("city", "area", "business_circle_type"):
        if not str(getattr(project, label)).strip():
            errors.append(f"{label} must not be empty")

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLES:
        warnings.append(
            f"business district type '{project.business_circle_type}' is not a known type; "
            "location factor defaults to 1.0"
        )

    for field in FIELD_RANGES:
        message = validate_field(field, getattr(project, field))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("at least one category proportion is required")
    else:
        for category, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"category '{category}' ratio {ratio:g} must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"category proportions sum to {total:.2f}, expected 1.00")

    for field, (low, high, label) in INDUSTRY_BENCHMARKS.items():
        value = getattr(project, field)
        if value < low or value > high:
            warnings.append(
                f"{label} {value:g} is outside the industry benchmark range {low:g}-{high:g}"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "ingredient + packaging + commission + platform fee ratios reach 100% of revenue; "
            "no unit margin is left"
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.0%} of revenue; unit margin is very thin"
        )

    if project.latitude == 0 and project.longitude == 0:
        warnings.append("coordinates are exactly (0, 0); please check the geolocation")

    if project.initial_investment < 3 * project.monthly_rent:
        warnings.append(
            "initial investment is less than three months of rent; please double-check it"
        )

    return errors, warnings
