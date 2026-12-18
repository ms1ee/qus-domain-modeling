"""Input range checks, logical consistency prompts and industry benchmark comparisons."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .settings import BENCHMARKS, EXPOSURE_RATES


@dataclass(frozen=True)
class ValidationRule:
    """Range rule for one input parameter, with a consistency hint."""

    parameter_name: str
    min_value: float
    max_value: float
    consistency_prompt: str = ""


VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be within -180 to 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be within -90 to 90 degrees."),
    ValidationRule("avg_item_price", 1.0, 1000.0,
                   "Average item price should be consistent with the district's price level."),
    ValidationRule("daily_customers", 0.0, 1_000_000.0,
                   "Daily customers is the passing traffic of the trade area."),
    ValidationRule("conversion_rate", 0.0, 1.0,
                   "In-store conversion above 40% is unusual for chain restaurants."),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9,
                   "Ingredient cost ratio is usually 28%-35% of price."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5,
                   "Packaging cost ratio is usually 2%-5% of price."),
    ValidationRule("monthly_rent", 0.0, 10_000_000.0, "Monthly rent must be non-negative."),
    ValidationRule("monthly_labor_cost", 0.0, 10_000_000.0,
                   "Core labor cost should be consistent with staffing levels."),
    ValidationRule("monthly_marketing_cost", 0.0, 10_000_000.0,
                   "Promotional spend should be consistent with revenue scale."),
    ValidationRule("commission_rate", 0.0, 0.5,
                   "Delivery commission is usually below 18%."),
    ValidationRule("platform_fee_rate", 0.0, 0.5,
                   "Platform fees are usually below 6%."),
    ValidationRule("initial_investment", 0.0, 100_000_000.0,
                   "Initial investment drives depreciation and payback."),
    ValidationRule("subsidy_rate", 0.0, 0.5,
                   "Platform subsidy rates above 50% are not sustainable."),
    ValidationRule("price_elasticity", 0.0, 5.0,
                   "Price elasticity coefficient is usually between 0.5 and 3."),
    ValidationRule("category_influence_factor", 0.5, 2.0,
                   "Category influence factor scales the category match effect."),
)

RULES_BY_NAME = {rule.parameter_name: rule for rule in VALIDATION_RULES}


def _is_finite(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def check_value_in_range(parameter_name: str, value) -> Optional[str]:
    """Return an error message if the value is outside its rule, otherwise None."""
    rule = RULES_BY_NAME.get(parameter_name)
    if rule is None:
        return None
    if not _is_finite(value):
        return f"{parameter_name} must be a finite number."
    if not rule.min_value <= float(value) <= rule.max_value:
        return (f"{parameter_name}={value} is outside the allowed range "
                f"[{rule.min_value}, {rule.max_value}].")
    return None


def find_range_errors(project) -> List[str]:
    """Collect all hard range and structural errors of a project."""
    errors: List[str] = []
    for rule in VALIDATION_RULES:
        message = check_value_in_range(rule.parameter_name, getattr(project, rule.parameter_name, None))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for name, ratio in project.categories.items():
            if not _is_finite(ratio) or not 0.0 <= float(ratio) <= 1.0:
                errors.append(f"Category '{name}' proportion must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions must sum to 1.00 (current sum {total:.2f}).")
    return errors


def find_consistency_warnings(project) -> List[str]:
    """Logical consistency prompts that do not block the analysis."""
    warnings: List[str] = []
    cost_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                  + project.commission_rate + project.platform_fee_rate)
    if cost_ratio >= 0.80:
        warnings.append(f"Variable cost ratios add up to {cost_ratio:.0%} of price; margins will be very thin.")
    if project.business_circle_type.lower() not in EXPOSURE_RATES:
        warnings.append(f"Unknown business district type '{project.business_circle_type}'; "
                        "the default exposure rate will be used.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be 0 months.")
    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("Zero price elasticity means platform subsidies will not raise order volume.")
    if project.monthly_rent + project.monthly_labor_cost > 0 and project.daily_customers == 0:
        warnings.append("Fixed costs are positive but daily customers is zero; the store cannot earn revenue.")
    return warnings


def find_benchmark_warnings(project) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    warnings: List[str] = []

    def compare(field: str, label: str) -> None:
        low, high = BENCHMARKS[field]
        value = getattr(project, field)
        if not low <= value <= high:
            warnings.append(f"{label} {value:.1%} is outside the industry benchmark "
                            f"{low:.0%}-{high:.0%}.")

    compare("ingredient_cost_ratio", "Ingredient cost ratio")
    compare("packaging_cost_ratio", "Packaging cost ratio")
    compare("conversion_rate", "In-store conversion rate")
    compare("commission_rate", "Delivery commission rate")
    compare("platform_fee_rate", "Platform fee rate")
    return warnings


def validate_project(project) -> List[str]:
    """Raise ValueError on hard errors; otherwise return consistency and benchmark warnings."""
    errors = find_range_errors(project)
    if errors:
        raise ValueError("; ".join(errors))
    return find_consistency_warnings(project) + find_benchmark_warnings(project)
