"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

from typing import List, Tuple

from .project_models import Project

DAYS_PER_MONTH = 30

NUMERIC_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.2),
    "initial_investment": (0.0, 1_000_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.5, 2.0),
}

# (low, high, label) typical industry benchmark ranges for critical metrics
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.35, "ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "packaging cost ratio"),
    "commission_rate": (0.10, 0.25, "platform commission rate"),
    "platform_fee_rate": (0.0, 0.01, "platform payment fee rate"),
    "conversion_rate": (0.15, 0.45, "in-store conversion rate"),
}

BENCHMARK_RENT_SHARE = (0.08, 0.12)
BENCHMARK_LABOR_SHARE = (0.20, 0.30)


def _check_range(errors: List[str], label: str, value: float, low: float, high: float) -> None:
    if not (low <= value <= high):
        errors.append(f"{label} = {value:g} is outside the valid range [{low:g}, {high:g}]")


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Store name must not be empty.")

    for attr, (low, high) in NUMERIC_RANGES.items():
        _check_range(errors, attr, float(getattr(project, attr)), low, high)

    if not project.city:
        warnings.append("City is not specified.")
    if not project.area:
        warnings.append("Region (area) is not specified.")

    cats = project.categories
    if not cats:
        warnings.append("No category composition provided.")
    else:
        if any(v < 0 for v in cats.values()):
            errors.append("Category ratios must not be negative.")
        total = sum(cats.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total * 100:.1f}%; they will be normalised to 100%."
            )

    cost_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_total >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient + packaging + commission + platform fee) "
            "must total less than 100% of the item price."
        )

    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Conversion rate is 0; no orders will be forecast.")
    if project.subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")
    if project.price_elasticity > 3.0:
        warnings.append("Price elasticity above 3.0 implies extreme demand sensitivity.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")

    for attr, (low, high, label) in INDUSTRY_BENCHMARKS.items():
        value = float(getattr(project, attr))
        if value < low or value > high:
            warnings.append(
                f"{label} {value * 100:.1f}% is outside the industry benchmark "
                f"{low * 100:.1f}%-{high * 100:.1f}%."
            )

    rough_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    if rough_revenue > 0:
        rent_share = project.monthly_rent / rough_revenue
        if rent_share > BENCHMARK_RENT_SHARE[1]:
            warnings.append(
                f"Rent is about {rent_share * 100:.1f}% of estimated revenue, above the "
                f"{BENCHMARK_RENT_SHARE[1] * 100:.0f}% benchmark."
            )
        labor_share = project.monthly_labor_cost / rough_revenue
        if labor_share > BENCHMARK_LABOR_SHARE[1]:
            warnings.append(
                f"Labour cost is about {labor_share * 100:.1f}% of estimated revenue, above the "
                f"{BENCHMARK_LABOR_SHARE[1] * 100:.0f}% benchmark."
            )

    return errors, warnings


def require_valid(project: Project) -> List[str]:
    """Raise ValueError when the project has blocking errors; otherwise return warnings."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
