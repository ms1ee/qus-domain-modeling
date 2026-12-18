"""Input range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math

from .project_models import Project

# Hard validation ranges for numeric inputs (inclusive).
VALIDATION_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 1e9),
}

# Industry benchmark ranges (low, high) for critical metrics.
BENCHMARKS: dict[str, tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.03, 0.08),
    "conversion_rate": (0.20, 0.50),
    "commission_rate": (0.10, 0.20),
    "platform_fee_rate": (0.00, 0.10),
    "rent_share": (0.00, 0.12),
    "labor_share": (0.00, 0.25),
    "marketing_share": (0.00, 0.05),
    "payback_months": (0.0, 24.0),
}

KNOWN_BUSINESS_CIRCLE_TYPES: tuple[str, ...] = (
    "core commercial",
    "commercial",
    "transport hub",
    "office",
    "residential",
    "community",
    "campus",
    "tourist",
    "entertainment",
)

CATEGORY_SUM_TOLERANCE = 0.01


def validate_project(project: Project) -> list[str]:
    """Return a list of blocking error messages (empty list means valid)."""
    errors: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in VALIDATION_RANGES.items():
        raw = getattr(project, field_name)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            errors.append(f"{field_name} must be a number, got {raw!r}.")
            continue
        if not math.isfinite(value) or not (low <= value <= high):
            errors.append(
                f"{field_name} = {value} is outside the valid range [{low}, {high}]."
            )

    if not project.categories:
        errors.append("At least one category must be defined.")
    else:
        for category, ratio in project.categories.items():
            if not str(category).strip():
                errors.append("Category names must not be empty.")
            try:
                value = float(ratio)
            except (TypeError, ValueError):
                errors.append(f"Category '{category}' share must be a number.")
                continue
            if not (0.0 <= value <= 1.0):
                errors.append(f"Category '{category}' share {value} must be within [0, 1].")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            errors.append(
                f"Category proportions must sum to 100% (current sum {total * 100:.1f}%)."
            )
    return errors


def check_consistency(project: Project) -> list[str]:
    """Return logical consistency and benchmark warnings (non-blocking)."""
    warnings: list[str] = []

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            "Variable cost ratios add up to "
            f"{variable_ratio * 100:.1f}% of revenue; the store cannot be profitable."
        )

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a standard type; "
            "the default location factor (1.0) will be used."
        )

    if project.daily_customers == 0:
        warnings.append("Daily customer flow is zero; forecast orders will be zero.")

    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero months.")

    if project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost == 0:
        warnings.append("All fixed operating costs are zero; please confirm the inputs.")

    benchmark_checks = {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "conversion_rate": project.conversion_rate,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
    }
    for key, value in benchmark_checks.items():
        status = benchmark_status(key, value)
        if status != "within":
            low, high = BENCHMARKS[key]
            warnings.append(
                f"{key} = {value * 100:.1f}% is {status} the industry benchmark "
                f"({low * 100:.0f}%-{high * 100:.0f}%)."
            )
    return warnings


def benchmark_status(metric: str, value: float) -> str:
    """Return 'below', 'within' or 'above' relative to the benchmark range."""
    low, high = BENCHMARKS[metric]
    if value < low:
        return "below"
    if value > high:
        return "above"
    return "within"


def ensure_valid(project: Project) -> None:
    """Raise ValueError with all blocking errors if the project is invalid."""
    errors = validate_project(project)
    if errors:
        raise ValueError("\n".join(errors))
