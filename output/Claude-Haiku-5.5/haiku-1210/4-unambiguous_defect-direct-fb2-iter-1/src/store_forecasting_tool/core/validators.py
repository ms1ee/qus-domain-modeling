"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from .project_models import Project

# field -> (min, max, human readable label)
RANGE_RULES: dict[str, tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "longitude"),
    "latitude": (-90.0, 90.0, "latitude"),
    "avg_item_price": (1.0, 1000.0, "average item price"),
    "daily_customers": (1.0, 50000.0, "daily customers"),
    "conversion_rate": (0.0, 1.0, "in-store conversion rate"),
    "ingredient_cost_ratio": (0.0, 0.9, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.3, "packaging cost ratio"),
    "monthly_rent": (0.0, 2_000_000.0, "monthly rent"),
    "monthly_labor_cost": (0.0, 5_000_000.0, "monthly labor cost"),
    "monthly_marketing_cost": (0.0, 1_000_000.0, "monthly marketing cost"),
    "commission_rate": (0.0, 0.5, "commission rate"),
    "platform_fee_rate": (0.0, 0.5, "platform fee rate"),
    "initial_investment": (0.0, 10_000_000.0, "initial investment"),
    "subsidy_rate": (0.0, 0.5, "platform subsidy rate"),
    "price_elasticity": (0.0, 5.0, "price elasticity coefficient"),
    "category_influence_factor": (0.5, 2.0, "category influence factor"),
}

# Industry benchmark values used for advisory warnings.
BENCHMARK_CONVERSION_RANGE = (0.10, 0.35)
BENCHMARK_INGREDIENT_RATIO_MAX = 0.35
BENCHMARK_PACKAGING_RATIO_MAX = 0.05
BENCHMARK_GROSS_MARGIN_MIN = 0.60
BENCHMARK_RENT_RATIO_MAX = 0.15
BENCHMARK_LABOR_RATIO_MAX = 0.25
BENCHMARK_PAYBACK_MAX_MONTHS = 24.0
BENCHMARK_PLATFORM_RATIO_MAX = 0.25


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``. Errors must be fixed before the project
    is considered usable; warnings are logical consistency prompts or
    benchmark deviations.
    """
    errors: list[str] = []
    warnings: list[str] = []

    for field_name in ("name", "city", "area", "business_circle_type"):
        if not str(getattr(project, field_name)).strip():
            errors.append(f"{field_name} must not be empty")

    for field_name, (low, high, label) in RANGE_RULES.items():
        value = float(getattr(project, field_name))
        if not (low <= value <= high):
            errors.append(f"{label} = {value} is outside the allowed range [{low}, {high}]")

    if not project.categories:
        errors.append("at least one menu category is required")
    else:
        if any(v < 0 for v in project.categories.values()):
            errors.append("category ratios must not be negative")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"category ratios sum to {total:.2%}; they will be normalised to 100%"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append("variable cost ratios reach or exceed 100% of revenue")
    elif variable_ratio > 0.7:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.1%}, leaving little contribution margin"
        )

    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("price elasticity is 0, so the platform subsidy will not change order volume")

    low, high = BENCHMARK_CONVERSION_RANGE
    if not (low <= project.conversion_rate <= high):
        warnings.append(
            f"in-store conversion rate {project.conversion_rate:.1%} is outside the "
            f"benchmark range {low:.0%}-{high:.0%}"
        )
    if project.ingredient_cost_ratio > BENCHMARK_INGREDIENT_RATIO_MAX:
        warnings.append(
            f"ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the "
            f"{BENCHMARK_INGREDIENT_RATIO_MAX:.0%} benchmark"
        )
    if project.packaging_cost_ratio > BENCHMARK_PACKAGING_RATIO_MAX:
        warnings.append(
            f"packaging cost ratio {project.packaging_cost_ratio:.1%} exceeds the "
            f"{BENCHMARK_PACKAGING_RATIO_MAX:.0%} benchmark"
        )
    platform_ratio = project.commission_rate + project.platform_fee_rate
    if platform_ratio > BENCHMARK_PLATFORM_RATIO_MAX:
        warnings.append(
            f"commission plus platform fees total {platform_ratio:.1%}, above the "
            f"{BENCHMARK_PLATFORM_RATIO_MAX:.0%} benchmark"
        )
    if project.daily_customers * project.conversion_rate < 1:
        warnings.append("expected daily orders are below 1; check customers and conversion rate")

    return errors, warnings
