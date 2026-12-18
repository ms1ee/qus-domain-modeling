"""Validation rules, consistency checks and industry benchmark values."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .project_models import BenchmarkValue, NUMERIC_FIELDS, TEXT_FIELDS, ValidationRule


VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    ValidationRule("avg_item_price", 1.0, 1000.0, "Average item price must be between 1 and 1000."),
    ValidationRule("daily_customers", 0.0, 100000.0, "Daily customer exposure must be between 0 and 100000."),
    ValidationRule("conversion_rate", 0.0, 1.0, "Order conversion rate must be between 0% and 100%."),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "Ingredient cost ratio must be between 0 and 1."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "Packaging cost ratio must be between 0 and 0.5."),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "Monthly rent must be between 0 and 10,000,000."),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0, "Monthly labor cost must be between 0 and 10,000,000."),
    ValidationRule("monthly_marketing_cost", 0.0, 5000000.0, "Monthly marketing cost must be between 0 and 5,000,000."),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate must be between 0 and 0.5."),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate must be between 0 and 0.5."),
    ValidationRule("initial_investment", 0.0, 100000000.0, "Initial investment must be between 0 and 100,000,000."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be between 0% and 50%."),
    ValidationRule("price_elasticity", 0.0, 10.0, "Price elasticity coefficient must be between 0 and 10."),
    ValidationRule("category_influence", 0.0, 5.0, "Category influence factor must be between 0 and 5."),
    ValidationRule("category_ratio", 0.0, 1.0, "Each category proportion must be between 0 and 1."),
]

_RULE_INDEX: Dict[str, ValidationRule] = {rule.field_name: rule for rule in VALIDATION_RULES}

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "gross_profit_margin": BenchmarkValue(
        "Gross profit margin", 0.60, "Chain restaurant industry typical range 55%-65%"
    ),
    "ingredient_cost_ratio": BenchmarkValue(
        "Ingredient cost ratio", 0.32, "Chain restaurant industry typical range 28%-35% of revenue"
    ),
    "labor_cost_ratio": BenchmarkValue(
        "Labor cost ratio", 0.25, "Chain restaurant industry typical range 20%-25% of revenue"
    ),
    "rent_cost_ratio": BenchmarkValue(
        "Rent cost ratio", 0.10, "Chain restaurant industry typical range 8%-10% of revenue"
    ),
    "net_profit_margin": BenchmarkValue(
        "Net profit margin", 0.10, "Chain restaurant industry typical range 8%-12%"
    ),
    "payback_period_months": BenchmarkValue(
        "Payback period (months)", 24.0, "Chain restaurant industry typical range 18-24 months"
    ),
}

# True when a larger metric value is better than the benchmark.
BENCHMARK_HIGHER_IS_BETTER: Dict[str, bool] = {
    "gross_profit_margin": True,
    "ingredient_cost_ratio": False,
    "labor_cost_ratio": False,
    "rent_cost_ratio": False,
    "net_profit_margin": True,
    "payback_period_months": False,
}

CATEGORY_SUM_TOLERANCE = 0.01


def check_value_range(field_name: str, value: float) -> Optional[str]:
    """Return the rule message if the value is out of range, otherwise None."""
    rule = _RULE_INDEX.get(field_name)
    if rule is None:
        return None
    if value < rule.min_value or value > rule.max_value:
        return rule.message
    return None


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are range violations and
    logically impossible configurations; warnings are consistency prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    for field in TEXT_FIELDS:
        value = getattr(project, field, "")
        if field == "name" and not str(value).strip():
            errors.append("Store name must not be empty.")

    for field in NUMERIC_FIELDS:
        value = getattr(project, field, None)
        if value is None:
            errors.append(f"{field} is missing.")
            continue
        message = check_value_range(field, float(value))
        if message:
            errors.append(f"{field}: {message}")

    for attr in ("platform_subsidy_rate", "price_elasticity", "category_influence"):
        value = getattr(project, attr, None)
        if value is not None:
            message = check_value_range(attr, float(value))
            if message:
                errors.append(f"{attr}: {message}")

    for category, ratio in project.categories.items():
        message = check_value_range("category_ratio", float(ratio))
        if message:
            errors.append(f"Category '{category}': {message}")

    # Consistency checks
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they are expected to sum to 1.00."
            )
    else:
        warnings.append("No category composition has been entered.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient, packaging, commission, platform fee) "
            "add up to 100% or more of revenue; the store can never be profitable."
        )
    elif variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio * 100:.1f}% of revenue, "
            "leaving very little contribution margin."
        )

    if project.conversion_rate > 0.8:
        warnings.append("Order conversion rate above 80% is unusually high.")
    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high.")
    if project.initial_investment <= 0:
        warnings.append("No initial investment entered; payback period will be reported as 0.")
    if project.daily_customers <= 0:
        warnings.append("Daily customer exposure is zero; no orders will be forecast.")

    return errors, warnings
