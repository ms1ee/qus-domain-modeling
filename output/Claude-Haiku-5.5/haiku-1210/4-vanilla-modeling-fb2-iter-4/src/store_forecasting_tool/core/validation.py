"""Range checks, logical-consistency prompts and industry benchmark comparison."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from .project_models import Project

ERROR_PREFIX = "ERROR: "
WARNING_PREFIX = "WARNING: "
BENCHMARK_TOLERANCE = 0.02
DAYS_PER_MONTH = 30


@dataclass(frozen=True)
class ValidationRule:
    field_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    source: str


VALIDATION_RULES = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    ValidationRule("avg_item_price", 0.5, 500.0, "Average item price is outside a plausible range (CNY)."),
    ValidationRule("daily_customers", 0.0, 100000.0, "Daily passenger flow must be non-negative and plausible."),
    ValidationRule("conversion_rate", 0.0, 1.0, "Order conversion rate must be a fraction between 0 and 1."),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.8, "Ingredient cost ratio must be between 0 and 0.8."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost ratio must be between 0 and 0.3."),
    ValidationRule("monthly_rent", 0.0, 1000000.0, "Monthly rent must be non-negative and plausible (CNY)."),
    ValidationRule("monthly_labor_cost", 0.0, 2000000.0, "Monthly labor cost must be non-negative (CNY)."),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, "Monthly marketing cost must be non-negative (CNY)."),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate must be between 0 and 0.5."),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate must be between 0 and 0.5."),
    ValidationRule("initial_investment", 0.0, 10000000.0, "Initial investment must be non-negative (CNY)."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be between 0 and 0.5."),
    ValidationRule("price_elasticity", 0.0, 5.0, "Price elasticity coefficient must be between 0 and 5."),
    ValidationRule("category_influence_factor", 0.0, 3.0, "Category influence factor must be between 0 and 3."),
)

INDUSTRY_BENCHMARKS = (
    BenchmarkValue("ingredient_cost_ratio", 0.32, "chain restaurant industry average (indicative)"),
    BenchmarkValue("packaging_cost_ratio", 0.05, "chain restaurant industry average (indicative)"),
    BenchmarkValue("commission_rate", 0.18, "delivery platform typical commission (indicative)"),
    BenchmarkValue("platform_fee_rate", 0.06, "delivery platform typical service fee (indicative)"),
    BenchmarkValue("conversion_rate", 0.35, "in-store order conversion target (indicative)"),
)

_RULE_INDEX: Dict[str, ValidationRule] = {rule.field_name: rule for rule in VALIDATION_RULES}


def get_rule(field_name: str) -> Optional[ValidationRule]:
    return _RULE_INDEX.get(field_name)


def check_value_range(field_name: str, value) -> Optional[str]:
    """Return an error message if the value is outside the rule range, otherwise None."""
    rule = _RULE_INDEX.get(field_name)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field_name}: value must be numeric."
    if not math.isfinite(number) or number < rule.min_value or number > rule.max_value:
        return f"{rule.message} Allowed range: [{rule.min_value:g}, {rule.max_value:g}]."
    return None


def check_ranges(project: Project) -> List[str]:
    issues: List[str] = []
    if not str(project.name).strip():
        issues.append(ERROR_PREFIX + "Project name must not be empty.")
    for rule in VALIDATION_RULES:
        value = getattr(project, rule.field_name, None)
        if value is None:
            continue
        message = check_value_range(rule.field_name, value)
        if message:
            issues.append(ERROR_PREFIX + message)
    if not project.categories:
        issues.append(ERROR_PREFIX + "At least one category is required.")
    for name, ratio in project.categories.items():
        if ratio < 0 or ratio > 1:
            issues.append(ERROR_PREFIX + f"Category '{name}' proportion must be between 0 and 1.")
    for name, factor in project.category_influence_factors.items():
        message = check_value_range("category_influence_factor", factor)
        if message:
            issues.append(ERROR_PREFIX + f"Category '{name}': {message}")
    return issues


def check_consistency(project: Project) -> List[str]:
    warnings: List[str] = []
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                WARNING_PREFIX + f"Category proportions sum to {total:.2f}; they should sum to 1.00."
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.insert(
            0,
            ERROR_PREFIX
            + f"Variable cost ratios add up to {variable_ratio:.0%} of price; no unit profit is possible.",
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            WARNING_PREFIX + f"Variable cost ratios add up to {variable_ratio:.0%} of price; margins are very thin."
        )
    if project.platform_subsidy_rate > 0.2:
        warnings.append(WARNING_PREFIX + "Platform subsidy rate above 20% is unusually high.")
    if project.daily_customers * project.conversion_rate < 1:
        warnings.append(WARNING_PREFIX + "Expected daily orders are below 1; check passenger flow and conversion.")
    rough_revenue = (
        project.daily_customers
        * project.conversion_rate
        * project.avg_item_price
        * (1 - project.platform_subsidy_rate)
        * DAYS_PER_MONTH
    )
    fixed = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if rough_revenue > 0 and fixed > rough_revenue:
        warnings.append(
            WARNING_PREFIX
            + "Fixed monthly costs exceed a rough revenue estimate; the store may be unprofitable."
        )
    if project.initial_investment == 0:
        warnings.append(
            WARNING_PREFIX + "Initial investment is zero; payback period is not meaningful."
        )
    return warnings


def compare_with_benchmarks(project: Project) -> List[str]:
    lines: List[str] = []
    for bench in INDUSTRY_BENCHMARKS:
        value = getattr(project, bench.metric_name, None)
        if value is None:
            continue
        diff = float(value) - bench.value
        if abs(diff) <= BENCHMARK_TOLERANCE:
            verdict = "in line with"
        elif diff > 0:
            verdict = "above"
        else:
            verdict = "below"
        lines.append(
            f"{bench.metric_name}: {float(value):.1%} vs benchmark {bench.value:.1%} "
            f"({bench.source}) - {verdict} benchmark"
        )
    return lines


def validate_project(project: Project) -> List[str]:
    return check_ranges(project) + check_consistency(project)


def has_errors(messages: List[str]) -> bool:
    return any(message.startswith(ERROR_PREFIX) for message in messages)
