"""Range checks and logical consistency prompts for input parameters."""

from __future__ import annotations

import math
from dataclasses import dataclass

INVALID_NAME_CHARS = set('\\/:*?"<>|')


@dataclass
class ValidationRule:
    parameterName: str
    minRange: float
    maxRange: float
    consistencyPrompt: str = ""


RULES: dict[str, ValidationRule] = {
    rule.parameterName: rule
    for rule in (
        ValidationRule("longitude", -180.0, 180.0,
                       "Longitude should fall within the city's coordinate range."),
        ValidationRule("latitude", -90.0, 90.0,
                       "Latitude should fall within the city's coordinate range."),
        ValidationRule("avg_item_price", 1.0, 1000.0,
                       "Average item price should be consistent with the category mix."),
        ValidationRule("daily_customers", 0.0, 100000.0,
                       "Daily customers should be consistent with the business district traffic."),
        ValidationRule("conversion_rate", 0.0, 1.0,
                       "In-store conversion above 60% is rarely sustainable."),
        ValidationRule("ingredient_cost_ratio", 0.0, 1.0,
                       "Ingredient plus packaging cost should stay below 100% of revenue."),
        ValidationRule("packaging_cost_ratio", 0.0, 1.0,
                       "Packaging cost should be consistent with the takeaway share."),
        ValidationRule("monthly_rent", 0.0, 10000000.0,
                       "Rent should be consistent with the store area and district type."),
        ValidationRule("monthly_labor_cost", 0.0, 10000000.0,
                       "Labor cost should be consistent with the seat count and opening hours."),
        ValidationRule("monthly_marketing_cost", 0.0, 10000000.0,
                       "Marketing spend should be consistent with the revenue scale."),
        ValidationRule("commission_rate", 0.0, 1.0,
                       "Commission rate should match the delivery platform contract."),
        ValidationRule("platform_fee_rate", 0.0, 1.0,
                       "Platform fee should match the delivery platform contract."),
        ValidationRule("initial_investment", 0.0, 100000000.0,
                       "Initial investment should be consistent with the store size."),
        ValidationRule("subsidy_rate", 0.0, 0.5,
                       "Platform subsidy rate is usually below 20%."),
        ValidationRule("price_elasticity", 0.0, 5.0,
                       "Price elasticity coefficient is usually between 0.5 and 3."),
        ValidationRule("category_influence", 0.0, 5.0,
                       "Category influence factor should stay within a plausible multiplier range."),
        ValidationRule("category_ratio", 0.0, 1.0,
                       "Each category proportion must be between 0% and 100%."),
    )
}


def check_value_ranges(values: dict[str, float]) -> list[str]:
    """Return a list of error messages for values outside their valid ranges."""
    errors: list[str] = []
    for name, value in values.items():
        rule = RULES.get(name)
        if rule is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            errors.append(f"{name} must be a number")
            continue
        if not math.isfinite(number):
            errors.append(f"{name} must be a finite number")
            continue
        if number < rule.minRange or number > rule.maxRange:
            errors.append(
                f"{name}={number:g} is outside the valid range "
                f"[{rule.minRange:g}, {rule.maxRange:g}]"
            )
    return errors


def consistency_prompts(values: dict[str, float]) -> list[str]:
    """Return logical consistency warnings for a set of parameter values."""
    prompts: list[str] = []
    ingredient = values.get("ingredient_cost_ratio")
    packaging = values.get("packaging_cost_ratio")
    if ingredient is not None and packaging is not None and ingredient + packaging >= 1.0:
        prompts.append("Ingredient and packaging costs together reach or exceed revenue; "
                       "check the cost ratios.")
    commission = values.get("commission_rate")
    platform = values.get("platform_fee_rate")
    if commission is not None and platform is not None and commission + platform > 0.5:
        prompts.append("Commission plus platform fee exceeds 50% of revenue; "
                       "verify the delivery platform terms.")
    conversion = values.get("conversion_rate")
    if conversion is not None and conversion > 0.6:
        prompts.append("In-store conversion above 60% is unusually high; verify the input.")
    fixed_keys = ("monthly_rent", "monthly_labor_cost", "monthly_marketing_cost")
    fixed_total = sum(float(values.get(k, 0.0) or 0.0) for k in fixed_keys)
    investment = values.get("initial_investment")
    if fixed_total > 0 and investment is not None and investment <= 0:
        prompts.append("Monthly fixed costs are recorded but no initial investment is set; "
                       "payback analysis will ignore capital recovery.")
    daily_customers = values.get("daily_customers")
    price = values.get("avg_item_price")
    if daily_customers is not None and price is not None and daily_customers > 0 and price <= 0:
        prompts.append("Daily customers are set but the average item price is zero.")
    return prompts


def category_prompts(categories: dict[str, float]) -> list[str]:
    """Return warnings about the category composition."""
    if not categories:
        return ["No category composition has been entered."]
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        return [f"Category proportions sum to {total:.1%}, expected 100%."]
    return []
