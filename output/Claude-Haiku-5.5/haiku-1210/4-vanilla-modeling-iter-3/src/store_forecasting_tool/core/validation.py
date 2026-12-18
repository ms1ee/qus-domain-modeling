"""Input validation: range checks, logical consistency prompts and benchmark comparison."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .config import BENCHMARKS, LOCATION_EXPOSURE_FACTORS

KNOWN_BUSINESS_CIRCLE_TYPES = tuple(LOCATION_EXPOSURE_FACTORS)
INVALID_NAME_CHARACTERS = '\\/:*?"<>|'


@dataclass(frozen=True)
class ValidationRule:
    """Range rule for one numeric input field."""

    field_name: str
    min_value: float
    max_value: float
    consistency_prompt: str


VALIDATION_RULES = (
    ValidationRule("avg_item_price", 5.0, 500.0,
                   "Check the average item price against the menu; outliers distort revenue."),
    ValidationRule("daily_customers", 0.0, 10000.0,
                   "Daily customer exposure should match the trade-area traffic survey."),
    ValidationRule("conversion_rate", 0.0, 1.0,
                   "Conversion rates above 50% are rare; confirm the traffic-to-order ratio."),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9,
                   "An ingredient ratio above 60% leaves little room for other costs."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3,
                   "Packaging above 30% of revenue is unusual; check the packaging spec."),
    ValidationRule("commission_rate", 0.0, 0.5,
                   "Commission rate should match the channel contract."),
    ValidationRule("platform_fee_rate", 0.0, 0.3,
                   "Platform fee rate should match the delivery platform agreement."),
    ValidationRule("monthly_rent", 0.0, 1000000.0,
                   "Monthly rent should match the signed lease."),
    ValidationRule("monthly_labor_cost", 0.0, 2000000.0,
                   "Labor cost should match the staffing plan."),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0,
                   "Marketing budget should match the promotion plan."),
    ValidationRule("initial_investment", 0.0, 50000000.0,
                   "Initial investment should include fit-out, equipment and deposits."),
    ValidationRule("latitude", -90.0, 90.0,
                   "Latitude must be a valid geographic coordinate."),
    ValidationRule("longitude", -180.0, 180.0,
                   "Longitude must be a valid geographic coordinate."),
)

RULE_BY_FIELD = {rule.field_name: rule for rule in VALIDATION_RULES}


def _label(field_name: str) -> str:
    return field_name.replace("_", " ")


def validate_project(project) -> tuple[list[str], list[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    elif any(ch in project.name for ch in INVALID_NAME_CHARACTERS):
        errors.append(f"Project name must not contain any of: {INVALID_NAME_CHARACTERS}")

    for rule in VALIDATION_RULES:
        value = float(getattr(project, rule.field_name))
        if math.isnan(value) or math.isinf(value):
            errors.append(f"{_label(rule.field_name)} must be a finite number.")
        elif not rule.min_value <= value <= rule.max_value:
            errors.append(
                f"{_label(rule.field_name)} ({value}) must be between "
                f"{rule.min_value} and {rule.max_value}."
            )

    if not 0.0 <= project.subsidy_rate < 0.5:
        errors.append("Platform subsidy rate must be in [0, 0.5).")
    if not 0.0 <= project.elasticity_coefficient <= 5.0:
        errors.append("Price elasticity coefficient must be in [0, 5].")
    if not 0.1 <= project.category_influence <= 3.0:
        errors.append("Category influence factor must be in [0.1, 3.0].")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Logical conflict: ingredient, packaging, commission and platform fee ratios "
            "together must stay below 100% of revenue."
        )

    if not project.categories:
        warnings.append("No category composition supplied; a single generic category will be assumed.")
    else:
        for category_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{category_name}' proportion ({ratio}) must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2%}; they should total 100%."
            )

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not recognized; "
            "an exposure factor of 1.0 will be used. Known types: "
            + ", ".join(KNOWN_BUSINESS_CIRCLE_TYPES) + "."
        )

    if project.conversion_rate > 0.5:
        warnings.append("Conversion rate above 50% is above typical industry levels; confirm the input.")

    if project.daily_customers == 0:
        warnings.append("Daily customer traffic is zero; the forecast will be zero.")

    estimated_revenue = (
        project.daily_customers * project.conversion_rate * project.avg_item_price * 30
    )
    fixed_operating = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if estimated_revenue > 0 and fixed_operating > 0.5 * estimated_revenue:
        warnings.append(
            "Rent, labor and marketing exceed 50% of the rough revenue estimate; "
            "check whether the cost inputs are realistic for this traffic level."
        )

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the industry "
            f"benchmark of {BENCHMARKS['ingredient_cost_ratio']:.0%}."
        )

    return errors, warnings


def ensure_valid(project) -> list[str]:
    """Raise ValueError when hard validation errors exist; otherwise return warnings."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
