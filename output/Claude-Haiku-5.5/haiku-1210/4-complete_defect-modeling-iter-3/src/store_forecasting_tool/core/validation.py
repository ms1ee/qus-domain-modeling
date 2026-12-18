"""Parameter validation, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .project_models import (
    CONSTRUCTOR_NUMERIC_FIELDS,
    SIMULATION_FIELDS,
    Project,
)


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for a critical metric."""

    metric_name: str
    value: float
    industry: str


@dataclass(frozen=True)
class ValidationRule:
    """Range rule for one input field, with an optional consistency prompt."""

    field_name: str
    min_value: float
    max_value: float
    logical_consistency_prompt: str = ""
    benchmark: Optional[BenchmarkValue] = None


_RULE_SPECS = (
    ("longitude", -180.0, 180.0, "Longitude should match the store city."),
    ("latitude", -90.0, 90.0, "Latitude should match the store city."),
    ("avg_item_price", 1.0, 1000.0,
     "Average item price should be consistent with the category mix and local price level."),
    ("daily_customers", 0.0, 100000.0,
     "Daily customer flow should be consistent with the business district type."),
    ("conversion_rate", 0.0, 1.0,
     "Order conversion rate should be consistent with the in-store exposure level."),
    ("ingredient_cost_ratio", 0.0, 1.0,
     "Ingredient cost ratio is typically 25%-40% of the item price for chain restaurants."),
    ("packaging_cost_ratio", 0.0, 0.5,
     "Packaging cost ratio is typically below 10% of the item price."),
    ("monthly_rent", 0.0, 10_000_000.0,
     "Monthly rent should be consistent with the business district type."),
    ("monthly_labor_cost", 0.0, 10_000_000.0,
     "Monthly labor cost should be consistent with the store size and opening hours."),
    ("monthly_marketing_cost", 0.0, 10_000_000.0,
     "Monthly marketing cost should be consistent with the planned promotions."),
    ("commission_rate", 0.0, 0.5,
     "Commission rate should match the platform contract."),
    ("platform_fee_rate", 0.0, 0.5,
     "Platform fee rate should match the platform contract."),
    ("initial_investment", 0.0, 100_000_000.0,
     "Initial investment should include decoration, equipment and deposits."),
    ("subsidy_rate", 0.0, 0.5,
     "Platform subsidy rate is typically between 0% and 20%."),
    ("price_elasticity", 0.0, 5.0,
     "Price elasticity coefficient is typically between 0.5 and 3.0."),
    ("category_influence_factor", 0.0, 5.0,
     "Category influence factor of 1.0 means no change to category effect."),
)

VALIDATION_RULES: Dict[str, ValidationRule] = {
    spec[0]: ValidationRule(spec[0], spec[1], spec[2], spec[3]) for spec in _RULE_SPECS
}

INDUSTRY_NAME = "Chain restaurant (industry average)"

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 0.60, INDUSTRY_NAME),
    "net_profit_margin": BenchmarkValue("net_profit_margin", 0.10, INDUSTRY_NAME),
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.35, INDUSTRY_NAME),
    "rent_to_revenue": BenchmarkValue("rent_to_revenue", 0.10, INDUSTRY_NAME),
    "labor_to_revenue": BenchmarkValue("labor_to_revenue", 0.25, INDUSTRY_NAME),
    "payback_period_months": BenchmarkValue("payback_period_months", 24.0, INDUSTRY_NAME),
}

HIGHER_IS_BETTER = frozenset({"gross_profit_margin", "net_profit_margin"})


def validate_field(field_name: str, value: Any) -> List[str]:
    """Range-check a single field. Returns a list of error messages (empty if valid)."""
    rule = VALIDATION_RULES.get(field_name)
    if rule is None:
        return []
    try:
        number = float(value)
    except (TypeError, ValueError):
        return [f"{field_name} must be a number."]
    if math.isnan(number) or number < rule.min_value or number > rule.max_value:
        message = (
            f"{field_name} = {number} is outside the allowed range "
            f"[{rule.min_value}, {rule.max_value}]."
        )
        return [message]
    return []


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``: errors are range violations, warnings are
    logical consistency prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")

    for field_name in CONSTRUCTOR_NUMERIC_FIELDS + SIMULATION_FIELDS:
        errors.extend(validate_field(field_name, getattr(project, field_name)))

    if not project.categories:
        errors.append("At least one category is required.")
    else:
        for category, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{category}' ratio {ratio} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2%}, expected 100%."
            )
        if len(project.categories) != 3:
            warnings.append(
                "Three-level category composition is expected; "
                f"found {len(project.categories)} categories."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of the item price, "
            "leaving very little contribution margin."
        )
    if project.ingredient_cost_ratio > 0.4:
        warnings.append(
            "Ingredient cost ratio above 40% is unusually high for chain restaurants."
        )
    if project.conversion_rate > 0.8:
        warnings.append("Order conversion rate above 80% is unusually optimistic.")
    if project.initial_investment > 0 and project.daily_customers == 0:
        warnings.append("Initial investment is set but daily customer flow is zero.")

    return errors, warnings


def benchmark_checks(results: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Compare analysis results against industry benchmarks.

    Each check is a dict with keys: metric, actual, benchmark, industry, passed.
    Metrics missing from ``results`` are skipped.
    """
    checks: List[Dict[str, Any]] = []
    for metric, bench in BENCHMARKS.items():
        if metric not in results:
            continue
        actual = float(results[metric])
        if metric in HIGHER_IS_BETTER:
            passed = actual >= bench.value
        else:
            passed = actual <= bench.value
        checks.append(
            {
                "metric": metric,
                "actual": actual,
                "benchmark": bench.value,
                "industry": bench.industry,
                "passed": passed,
            }
        )
    return checks
