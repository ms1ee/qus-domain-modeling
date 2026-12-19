"""Range checks, logical consistency prompts and industry benchmark values."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..config import DAYS_PER_MONTH


@dataclass
class BenchmarkValue:
    """Industry benchmark for a critical metric."""
    metric_name: str
    industry_value: float


BENCHMARKS: Dict[str, BenchmarkValue] = {
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.30),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.05),
    "labor_cost_ratio": BenchmarkValue("labor_cost_ratio", 0.25),
    "rent_cost_ratio": BenchmarkValue("rent_cost_ratio", 0.08),
    "marketing_cost_ratio": BenchmarkValue("marketing_cost_ratio", 0.05),
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 0.65),
    "conversion_rate": BenchmarkValue("conversion_rate", 0.30),
    "payback_period_months": BenchmarkValue("payback_period_months", 24.0),
}


@dataclass
class ValidationRule:
    """Range rule for one input parameter."""
    rule_name: str
    min_value: float
    max_value: float
    consistency_prompt: str = ""
    benchmarks: List[BenchmarkValue] = field(default_factory=list)

    def check(self, value) -> Optional[str]:
        """Return an error message if value is invalid, otherwise None."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return f"{self.rule_name} must be a number"
        if math.isnan(number) or number < self.min_value or number > self.max_value:
            return (f"{self.rule_name} = {value} is outside the allowed range "
                    f"[{self.min_value:g}, {self.max_value:g}]")
        return None


RULES: Dict[str, ValidationRule] = {
    "longitude": ValidationRule("longitude", -180.0, 180.0),
    "latitude": ValidationRule("latitude", -90.0, 90.0),
    "avg_item_price": ValidationRule("avg_item_price", 1.0, 500.0),
    "daily_customers": ValidationRule("daily_customers", 1.0, 10000.0),
    "conversion_rate": ValidationRule(
        "conversion_rate", 0.01, 1.0,
        benchmarks=[BENCHMARKS["conversion_rate"]]),
    "ingredient_cost_ratio": ValidationRule(
        "ingredient_cost_ratio", 0.0, 1.0,
        benchmarks=[BENCHMARKS["ingredient_cost_ratio"]]),
    "packaging_cost_ratio": ValidationRule(
        "packaging_cost_ratio", 0.0, 0.3,
        benchmarks=[BENCHMARKS["packaging_cost_ratio"]]),
    "monthly_rent": ValidationRule("monthly_rent", 0.0, 1e7),
    "monthly_labor_cost": ValidationRule("monthly_labor_cost", 0.0, 1e7),
    "monthly_marketing_cost": ValidationRule("monthly_marketing_cost", 0.0, 1e7),
    "commission_rate": ValidationRule("commission_rate", 0.0, 0.5),
    "platform_fee_rate": ValidationRule("platform_fee_rate", 0.0, 0.5),
    "initial_investment": ValidationRule("initial_investment", 0.0, 1e9),
    "subsidy_rate": ValidationRule("subsidy_rate", 0.0, 0.5),
    "price_elasticity": ValidationRule("price_elasticity", 0.1, 5.0),
    "category_influence": ValidationRule("category_influence", 0.5, 2.0),
}


def get_benchmark(metric_name: str) -> float:
    """Return the industry benchmark value for a metric."""
    return BENCHMARKS[metric_name].industry_value


def _estimated_monthly_revenue(project) -> float:
    return (project.avg_item_price * project.daily_customers
            * project.conversion_rate * DAYS_PER_MONTH)


def _consistency_warnings(project) -> List[str]:
    """Logical consistency prompts across several parameters."""
    warnings: List[str] = []
    variable = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                + project.commission_rate + project.platform_fee_rate)
    if variable >= 0.9:
        warnings.append(
            f"Consistency: variable cost ratios total {variable:.0%}, leaving less "
            f"than 10% of revenue for fixed costs and profit.")
    revenue = _estimated_monthly_revenue(project)
    fixed = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if revenue > 0 and fixed > 0.6 * revenue:
        warnings.append(
            "Consistency: monthly fixed costs exceed 60% of estimated revenue; "
            "check rent, labor and marketing inputs.")
    if project.conversion_rate > 0.6 and project.daily_customers < 50:
        warnings.append(
            "Consistency: a very high conversion rate with fewer than 50 daily "
            "customers is unusual; verify both inputs.")
    if project.subsidy_rate > 0.2:
        warnings.append(
            "Consistency: platform subsidy above 20% is far beyond typical levels.")
    if project.ingredient_cost_ratio > 1.5 * get_benchmark("ingredient_cost_ratio"):
        warnings.append(
            f"Benchmark: ingredient cost ratio {project.ingredient_cost_ratio:.0%} is well "
            f"above the industry benchmark of {get_benchmark('ingredient_cost_ratio'):.0%}.")
    if project.conversion_rate < 0.5 * get_benchmark("conversion_rate"):
        warnings.append(
            f"Benchmark: conversion rate {project.conversion_rate:.0%} is well below the "
            f"industry benchmark of {get_benchmark('conversion_rate'):.0%}.")
    return warnings


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []
    if not str(project.name).strip():
        errors.append("Project name must not be empty")
    for attr, rule in RULES.items():
        message = rule.check(getattr(project, attr, None))
        if message:
            errors.append(message)
    categories = project.categories or {}
    if not categories:
        errors.append("At least one category is required")
    else:
        for cname, ratio in categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cname}' proportion {ratio} must be between 0 and 1")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.1%}; consider adjusting them to total 100%")
    warnings.extend(_consistency_warnings(project))
    return errors, warnings
