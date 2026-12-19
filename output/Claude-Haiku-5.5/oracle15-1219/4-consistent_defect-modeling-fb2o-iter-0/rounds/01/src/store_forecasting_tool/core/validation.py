"""Input validation rules with range checks and logical consistency checks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ValidationRule:
    parameter_name: str
    min_value: float
    max_value: float
    consistency_prompt: str = ""


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must match the store's city location."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must match the store's city location."),
    ValidationRule("avg_item_price", 1.0, 500.0,
                   "Average item price should be consistent with the menu price band."),
    ValidationRule("daily_customers", 10.0, 100000.0,
                   "Daily traffic should be consistent with the business district type."),
    ValidationRule("conversion_rate", 0.0, 1.0,
                   "In-store conversion above 50% is unusual; check the traffic source."),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.70,
                   "Ingredient cost ratio is usually 25%-40% of the item price."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.20,
                   "Packaging cost ratio is usually 2%-6% of the item price."),
    ValidationRule("monthly_rent", 0.0, 500000.0,
                   "Monthly rent should be consistent with the area and store size."),
    ValidationRule("monthly_labor_cost", 0.0, 1000000.0,
                   "Labor cost should match the staffing plan."),
    ValidationRule("monthly_marketing_cost", 0.0, 200000.0,
                   "Promotional spending should match the marketing plan."),
    ValidationRule("commission_rate", 0.0, 0.30,
                   "Commission rate is set by the delivery platform contract."),
    ValidationRule("platform_fee_rate", 0.0, 0.25,
                   "Platform service fee is set by the delivery platform contract."),
    ValidationRule("initial_investment", 1.0, 10000000.0,
                   "Initial investment should include fit-out and equipment costs."),
    ValidationRule("subsidy_rate", 0.0, 0.50,
                   "Platform subsidy rate above 20% usually erodes margins."),
    ValidationRule("price_elasticity", 0.0, 5.0,
                   "Price elasticity around 1.5 is a common default."),
    ValidationRule("category_influence_factor", 0.5, 2.0,
                   "Category influence factor scales overall order volume."),
)

RULE_BY_NAME: dict[str, ValidationRule] = {r.parameter_name: r for r in VALIDATION_RULES}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and not math.isnan(value)


def check_range(parameter_name: str, value: Any) -> str | None:
    """Return an error message if the value is outside its range, otherwise None."""
    rule = RULE_BY_NAME.get(parameter_name)
    if rule is None:
        return None
    if not _is_number(value):
        return f"{parameter_name} must be a number."
    if not rule.min_value <= float(value) <= rule.max_value:
        return (f"{parameter_name}={value} is outside the allowed range "
                f"[{rule.min_value}, {rule.max_value}].")
    return None


def check_project(project: Any) -> dict[str, list[str]]:
    """Run range and consistency checks on a project object."""
    errors: list[str] = []
    warnings: list[str] = []

    for text_field in ("name", "city", "area", "business_circle_type"):
        if not str(getattr(project, text_field, "")).strip():
            errors.append(f"{text_field} must not be empty.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.parameter_name, None)
        message = check_range(rule.parameter_name, value)
        if message:
            errors.append(message)

    categories = getattr(project, "categories", {}) or {}
    if not categories:
        errors.append("At least one category is required.")
    else:
        for cat_name, ratio in categories.items():
            if not cat_name:
                errors.append("Category names must not be empty.")
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' proportion {ratio} must be within [0, 1].")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions sum to {total:.2f}; they must sum to 1.00.")

    if not errors:
        variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                          + project.commission_rate + project.platform_fee_rate)
        if variable_ratio >= 0.9:
            errors.append("Variable cost ratios sum to 90% or more of the price; no margin is left.")
        elif variable_ratio > 0.6:
            warnings.append("Variable cost ratios exceed 60% of the price; check the cost inputs.")

        if project.commission_rate + project.platform_fee_rate > 0.35:
            warnings.append("Platform commission and service fee together exceed 35%.")
        if project.conversion_rate > 0.5:
            warnings.append("In-store conversion rate above 50% is unusually high.")
        if project.subsidy_rate > 0.2:
            warnings.append("Platform subsidy above 20% may erode the unit price significantly.")
        if project.longitude == 0.0 and project.latitude == 0.0:
            warnings.append("Coordinates are (0, 0); confirm the store location.")
        if project.monthly_labor_cost == 0.0:
            warnings.append("Monthly labor cost is zero; confirm the staffing plan.")

    return {"errors": errors, "warnings": warnings}
