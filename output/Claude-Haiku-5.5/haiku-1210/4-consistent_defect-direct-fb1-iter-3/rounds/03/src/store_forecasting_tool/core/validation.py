"""Range checks, logical consistency checks and industry benchmark comparisons."""

from __future__ import annotations

from .project_models import Project

# Industry reference ranges: (low, high, description)
BENCHMARKS = {
    "conversion_rate": (0.15, 0.40, "in-store conversion of exposed customers"),
    "ingredient_cost_ratio": (0.28, 0.36, "ingredient cost as share of item price"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging cost as share of item price"),
    "commission_rate": (0.05, 0.20, "delivery commission rate"),
    "platform_fee_rate": (0.00, 0.06, "platform/payment fee rate"),
    "avg_item_price": (15.0, 150.0, "average item price (currency units)"),
}

# Benchmarks for critical metrics that are compared as shares of revenue.
REVENUE_SHARE_BENCHMARKS = {
    "labor": (0.20, 0.30, "labor cost share of monthly revenue"),
    "rent": (0.08, 0.15, "rent share of monthly revenue"),
}


def _check_range(errors: list[str], label: str, value: float, low: float, high: float) -> None:
    if not (low <= value <= high):
        errors.append(f"{label} = {value} is outside the allowed range [{low}, {high}]")


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty")
    if not project.city.strip():
        errors.append("City must not be empty")
    if not project.area.strip():
        errors.append("Region (area) must not be empty")

    _check_range(errors, "longitude", project.longitude, -180.0, 180.0)
    _check_range(errors, "latitude", project.latitude, -90.0, 90.0)
    if project.avg_item_price <= 0:
        errors.append("avg_item_price must be greater than 0")
    if project.daily_customers < 0:
        errors.append("daily_customers must not be negative")
    _check_range(errors, "conversion_rate", project.conversion_rate, 0.0, 1.0)
    _check_range(errors, "ingredient_cost_ratio", project.ingredient_cost_ratio, 0.0, 1.0)
    _check_range(errors, "packaging_cost_ratio", project.packaging_cost_ratio, 0.0, 1.0)
    _check_range(errors, "commission_rate", project.commission_rate, 0.0, 1.0)
    _check_range(errors, "platform_fee_rate", project.platform_fee_rate, 0.0, 1.0)
    for label in ("monthly_rent", "monthly_labor_cost", "monthly_marketing_cost", "initial_investment"):
        if getattr(project, label) < 0:
            errors.append(f"{label} must not be negative")

    subsidy = float(getattr(project, "platform_subsidy_rate", 0.0))
    _check_range(errors, "platform_subsidy_rate", subsidy, 0.0, 0.5)
    elasticity = float(getattr(project, "price_elasticity", 0.0))
    if elasticity < 0:
        errors.append("price_elasticity must not be negative")
    influence = float(getattr(project, "category_influence_factor", 1.0))
    if influence <= 0:
        errors.append("category_influence_factor must be greater than 0")

    # Category composition checks
    if not project.categories:
        warnings.append("No category composition provided")
    else:
        for category, ratio in project.categories.items():
            if not (0.0 <= ratio <= 1.0):
                errors.append(f"Category '{category}' ratio {ratio} must be within [0, 1]")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.3f}, expected 1.000")

    # Logical consistency checks
    variable_share = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_share >= 1.0:
        errors.append(
            f"Variable cost ratios sum to {variable_share:.2f}, leaving no gross margin"
        )
    elif variable_share > 0.9:
        warnings.append(
            f"Variable cost ratios sum to {variable_share:.2f}; contribution margin is very thin"
        )
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily_customers is 0")

    warnings.extend(check_benchmarks(project))
    return errors, warnings


def check_benchmarks(project: Project) -> list[str]:
    """Compare critical metrics against industry benchmark ranges."""
    messages: list[str] = []
    for field, (low, high, description) in BENCHMARKS.items():
        value = float(getattr(project, field))
        if value < low:
            messages.append(
                f"{field} = {value:g} is below the industry benchmark {low:g}-{high:g} ({description})"
            )
        elif value > high:
            messages.append(
                f"{field} = {value:g} is above the industry benchmark {low:g}-{high:g} ({description})"
            )
    return messages


def benchmark_revenue_share_warnings(
    labor_ratio: float, rent_ratio: float
) -> list[str]:
    """Warnings for labor and rent shares of revenue, compared with benchmarks."""
    messages: list[str] = []
    for key, share in (("labor", labor_ratio), ("rent", rent_ratio)):
        low, high, description = REVENUE_SHARE_BENCHMARKS[key]
        if share > high:
            messages.append(
                f"{description} is {share:.1%}, above the benchmark of {high:.0%}"
            )
    return messages
