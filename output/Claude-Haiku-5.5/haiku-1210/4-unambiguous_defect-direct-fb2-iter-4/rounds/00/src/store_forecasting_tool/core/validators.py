"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

from .project_models import Project

# field name -> (minimum, maximum, industry benchmark or None)
PARAMETER_RULES: dict = {
    "avg_item_price": (5.0, 500.0, 35.0),
    "daily_customers": (10.0, 10000.0, 300.0),
    "conversion_rate": (0.0, 1.0, 0.35),
    "ingredient_cost_ratio": (0.10, 0.60, 0.33),
    "packaging_cost_ratio": (0.0, 0.15, 0.04),
    "commission_rate": (0.0, 0.30, 0.05),
    "platform_fee_rate": (0.0, 0.30, 0.06),
    "monthly_rent": (0.0, 1_000_000.0, 20_000.0),
    "monthly_labor_cost": (0.0, 1_000_000.0, 50_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0, 5_000.0),
    "initial_investment": (0.0, 100_000_000.0, 300_000.0),
    "longitude": (-180.0, 180.0, None),
    "latitude": (-90.0, 90.0, None),
    "platform_subsidy_rate": (0.0, 0.5, 0.05),
    "price_elasticity": (0.0, 5.0, 1.5),
    "category_influence_factor": (0.5, 1.5, 1.0),
}

BUSINESS_CIRCLE_TYPES = (
    "core commercial",
    "commercial",
    "transport hub",
    "tourist",
    "office",
    "campus",
    "residential",
    "suburban",
)


def check_value(field_name: str, value) -> str | None:
    """Return an error message if ``value`` is outside the allowed range."""
    rule = PARAMETER_RULES.get(field_name)
    if rule is None:
        return None
    low, high, _ = rule
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name} must be a number."
    if number != number:  # NaN check
        return f"{field_name} must be a number."
    if number < low or number > high:
        return f"{field_name} = {number:g} is outside the allowed range [{low:g}, {high:g}]."
    return None


def normalize_categories(categories: dict) -> dict:
    """Clean category names and normalise the ratios so they sum to 1."""
    cleaned = {}
    for key, value in categories.items():
        try:
            ratio = float(value)
        except (TypeError, ValueError):
            continue
        name = str(key).strip()
        if name and ratio > 0:
            cleaned[name] = ratio
    total = sum(cleaned.values())
    if total <= 0:
        return {}
    return {name: ratio / total for name, ratio in cleaned.items()}


def benchmark_comparison(project: Project) -> list[str]:
    """Compare key metrics with industry benchmark values."""
    lines = []
    for field_name, (_, _, benchmark) in PARAMETER_RULES.items():
        if benchmark is None or benchmark == 0:
            continue
        value = float(getattr(project, field_name))
        deviation = (value - benchmark) / benchmark
        if abs(deviation) > 0.5:
            status = "well above" if deviation > 0 else "well below"
            lines.append(
                f"{field_name} = {value:g} is {status} the industry benchmark {benchmark:g}."
            )
    return lines


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project. Returns ``(errors, warnings)``."""
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name in PARAMETER_RULES:
        message = check_value(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        if any(float(v) < 0 for v in project.categories.values()):
            errors.append("Category ratios must not be negative.")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category ratios must sum to 1.0 (current sum {total:.3f}).")

    if project.business_circle_type.strip().lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "business_circle_type is not one of the standard types; default location factor 1.0 will be used."
        )

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 0.8:
        warnings.append(
            "Variable cost ratios consume 80% or more of revenue; the store is unlikely to be profitable."
        )

    if float(project.conversion_rate) > 0.8:
        warnings.append("Conversion rate above 80% is unusually high.")

    if float(project.initial_investment) == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")

    if float(project.platform_subsidy_rate) > 0 and float(project.price_elasticity) == 0:
        warnings.append("Platform subsidy is set but price elasticity is zero; no demand uplift will occur.")

    revenue_estimate = (
        float(project.daily_customers)
        * float(project.conversion_rate)
        * float(project.avg_item_price)
        * 30.0
    )
    fixed_costs = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
    )
    if revenue_estimate > 0 and fixed_costs > 0.8 * revenue_estimate:
        warnings.append(
            "Rent, labour and marketing exceed 80% of a rough revenue estimate; check cost inputs."
        )

    warnings.extend(benchmark_comparison(project))
    return errors, warnings
