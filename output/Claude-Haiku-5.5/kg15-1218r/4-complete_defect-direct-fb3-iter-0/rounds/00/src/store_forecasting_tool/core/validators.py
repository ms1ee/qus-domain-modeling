"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from .project_models import DAYS_PER_MONTH, Project

BUSINESS_CIRCLE_TYPES = (
    "office",
    "commercial",
    "university",
    "tourist",
    "residential",
    "mixed",
    "transit",
    "industrial",
)

# field -> (benchmark low, benchmark high, human readable label)
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.25, 0.35, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.02, 0.06, "Packaging cost ratio"),
    "commission_rate": (0.05, 0.20, "Delivery platform commission rate"),
    "platform_fee_rate": (0.00, 0.06, "Payment / platform fee rate"),
    "conversion_rate": (0.05, 0.30, "In-store conversion rate"),
    "subsidy_rate": (0.00, 0.10, "Platform subsidy rate"),
}

RATIO_FIELDS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "conversion_rate",
    "subsidy_rate",
)
MONEY_FIELDS = (
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)


def check_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project.

    Errors are hard range violations; warnings are logical-consistency or
    benchmark prompts that do not block the analysis.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    if any(ch in project.name for ch in "/\\:*?\"<>|"):
        errors.append("Project name must not contain path separators or special characters.")
    if not project.city:
        errors.append("City must not be empty.")

    if not -180.0 <= project.longitude <= 180.0:
        errors.append("Longitude must be between -180 and 180.")
    if not -90.0 <= project.latitude <= 90.0:
        errors.append("Latitude must be between -90 and 90.")
    if project.avg_item_price <= 0:
        errors.append("Average item price must be greater than 0.")
    if project.daily_customers < 0:
        errors.append("Daily customers (exposure) must not be negative.")

    for field_name in RATIO_FIELDS:
        value = getattr(project, field_name)
        if not 0.0 <= value <= 1.0:
            errors.append(f"{field_name} must be between 0% and 100%.")
    for field_name in MONEY_FIELDS:
        if getattr(project, field_name) < 0:
            errors.append(f"{field_name} must not be negative.")
    if project.price_elasticity < 0:
        errors.append("Price elasticity coefficient must not be negative.")
    if not 0.0 < project.category_influence <= 5.0:
        errors.append("Category influence factor must be in (0, 5].")

    if not project.categories:
        errors.append("At least one category ratio is required.")
    else:
        for name, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{name}' ratio must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category ratios sum to {total:.2f}, expected 1.00. They will be "
                "treated as relative shares."
            )

    if project.business_circle_type.lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Unknown business district type '{project.business_circle_type}'. "
            f"Known types: {', '.join(BUSINESS_CIRCLE_TYPES)}."
        )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, "
            "leaving very little contribution margin."
        )

    for field_name, (low, high, label) in INDUSTRY_BENCHMARKS.items():
        value = getattr(project, field_name)
        if not low <= value <= high:
            warnings.append(
                f"{label} is {value:.1%}, outside the industry benchmark "
                f"{low:.0%}-{high:.0%}."
            )

    potential_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * DAYS_PER_MONTH
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if potential_revenue > 0 and fixed_costs > potential_revenue:
        warnings.append(
            "Fixed monthly costs (rent, labor, marketing) exceed the potential "
            "monthly revenue implied by traffic and conversion."
        )

    return errors, warnings


def validate_project(project: Project) -> list[str]:
    """Raise ValueError on hard errors; otherwise return the warning messages."""
    errors, warnings = check_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
