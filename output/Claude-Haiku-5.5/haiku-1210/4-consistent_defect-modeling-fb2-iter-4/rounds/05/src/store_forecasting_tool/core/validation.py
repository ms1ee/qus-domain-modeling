"""Input validation, logical consistency prompts and industry benchmark values."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    min_value: float
    max_value: float
    consistency_prompt: str = ""


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float


VALIDATION_RULES: Dict[str, ValidationRule] = {
    "longitude": ValidationRule(-180.0, 180.0),
    "latitude": ValidationRule(-90.0, 90.0),
    "avg_item_price": ValidationRule(
        5.0, 500.0,
        "Check the average item price against the target segment (chain fast-casual is typically 20-80 CNY)."),
    "daily_customers": ValidationRule(
        0.0, 20000.0,
        "Daily exposed customers should be consistent with the location's foot traffic."),
    "conversion_rate": ValidationRule(
        0.0, 1.0,
        "An in-store conversion rate above 60% is unusually high; please verify."),
    "ingredient_cost_ratio": ValidationRule(
        0.0, 1.0,
        "An ingredient cost ratio above 50% leaves very little room for profit."),
    "packaging_cost_ratio": ValidationRule(0.0, 1.0),
    "monthly_rent": ValidationRule(0.0, 1_000_000.0),
    "monthly_labor_cost": ValidationRule(0.0, 1_000_000.0),
    "monthly_marketing_cost": ValidationRule(0.0, 1_000_000.0),
    "commission_rate": ValidationRule(0.0, 0.5),
    "platform_fee_rate": ValidationRule(0.0, 0.3),
    "initial_investment": ValidationRule(0.0, 10_000_000.0),
    "subsidy_rate": ValidationRule(
        0.0, 0.5, "Platform subsidies above 20% are rarely sustainable; please verify."),
    "price_elasticity": ValidationRule(0.0, 5.0),
    "category_influence_factor": ValidationRule(0.1, 3.0),
}

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.32),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.04),
    "commission_rate": BenchmarkValue("commission_rate", 0.18),
    "platform_fee_rate": BenchmarkValue("platform_fee_rate", 0.06),
    "conversion_rate": BenchmarkValue("conversion_rate", 0.30),
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 0.60),
    "labor_to_revenue": BenchmarkValue("labor_to_revenue", 0.25),
    "rent_to_revenue": BenchmarkValue("rent_to_revenue", 0.10),
    "marketing_to_revenue": BenchmarkValue("marketing_to_revenue", 0.08),
}


def check_range(field: str, value: float) -> Optional[str]:
    """Return an error message if value is outside the configured range, else None."""
    rule = VALIDATION_RULES.get(field)
    if rule is None:
        return None
    if not math.isfinite(float(value)):
        return f"{field} must be a finite number"
    if value < rule.min_value or value > rule.max_value:
        return f"{field} = {value:g} is outside the allowed range [{rule.min_value:g}, {rule.max_value:g}]"
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, prompts): errors are hard range/format violations; prompts are
        logical consistency hints that do not block the analysis.
    """
    errors: List[str] = []
    prompts: List[str] = []

    for field in ("name", "city", "area", "business_circle_type"):
        if not getattr(project, field):
            errors.append(f"{field} must not be empty")

    for field, rule in VALIDATION_RULES.items():
        problem = check_range(field, float(getattr(project, field)))
        if problem:
            errors.append(problem)
        elif rule.consistency_prompt and _rule_triggered(project, field):
            prompts.append(f"{field}: {rule.consistency_prompt}")

    if not project.categories:
        errors.append("at least one category is required")
    else:
        for name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"category '{name}' proportion {ratio:g} must be within [0, 1]")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"category proportions must sum to 1.0 (current total {total:.3f})")

    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    if variable_ratio >= 0.8:
        prompts.append(f"variable cost ratio is {variable_ratio:.0%}; the store may never be profitable.")
    fixed_monthly = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if project.initial_investment > 0 and fixed_monthly == 0:
        prompts.append("initial investment is positive but monthly fixed costs are zero; please check.")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        prompts.append("exposed customers exist but the conversion rate is zero; no orders will be forecast.")
    if project.price_elasticity == 0 and project.subsidy_rate > 0:
        prompts.append("price elasticity is zero, so the subsidy will not change order volume.")
    return errors, prompts


def _rule_triggered(project: Project, field: str) -> bool:
    value = float(getattr(project, field))
    if field == "avg_item_price":
        return value < 20 or value > 80
    if field == "daily_customers":
        return value == 0
    if field == "conversion_rate":
        return value > 0.6
    if field == "ingredient_cost_ratio":
        return value > 0.5
    return False


def benchmark_messages(project: Project) -> List[str]:
    """Compare key input metrics against industry benchmark values."""
    messages: List[str] = []
    checks = [
        ("ingredient_cost_ratio", project.ingredient_cost_ratio, "lower"),
        ("packaging_cost_ratio", project.packaging_cost_ratio, "lower"),
        ("commission_rate", project.commission_rate, "lower"),
        ("platform_fee_rate", project.platform_fee_rate, "lower"),
        ("conversion_rate", project.conversion_rate, "higher"),
    ]
    for field, actual, direction in checks:
        bench = BENCHMARKS[field].value
        if direction == "lower" and actual > bench:
            messages.append(f"{field}: {actual:.2%} is above the industry benchmark {bench:.2%}")
        elif direction == "higher" and actual < bench:
            messages.append(f"{field}: {actual:.2%} is below the industry benchmark {bench:.2%}")
        else:
            messages.append(f"{field}: {actual:.2%} is within the industry benchmark ({bench:.2%})")
    return messages
