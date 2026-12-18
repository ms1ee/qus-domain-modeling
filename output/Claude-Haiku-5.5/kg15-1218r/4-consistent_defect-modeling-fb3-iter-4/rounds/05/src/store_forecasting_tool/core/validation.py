"""Validation rules, industry benchmarks and consistency checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range of a project parameter."""

    parameter_name: str
    min_value: float
    max_value: float

    def check(self, value: float) -> bool:
        return self.min_value <= float(value) <= self.max_value


VALIDATION_RULES = (
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("avg_item_price", 1.0, 1000.0),
    ValidationRule("daily_customers", 1.0, 100000.0),
    ValidationRule("conversion_rate", 0.0, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5),
    ValidationRule("monthly_rent", 0.0, 2000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 5000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.5),
    ValidationRule("initial_investment", 0.0, 50000000.0),
)

RULES_BY_NAME: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in VALIDATION_RULES}

CATEGORY_RATIO_RULE = ValidationRule("category_ratio", 0.0, 1.0)

CATEGORY_SUM_TOLERANCE = 0.01


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for a critical metric."""

    metric_name: str
    industry_value: float
    higher_is_better: bool


BENCHMARKS = (
    BenchmarkValue("ingredient_cost_ratio", 0.30, False),
    BenchmarkValue("packaging_cost_ratio", 0.05, False),
    BenchmarkValue("commission_rate", 0.18, False),
    BenchmarkValue("conversion_rate", 0.25, True),
    BenchmarkValue("gross_profit_margin", 0.60, True),
    BenchmarkValue("labor_cost_ratio", 0.25, False),
    BenchmarkValue("rent_cost_ratio", 0.10, False),
)

BENCHMARKS_BY_NAME: Dict[str, BenchmarkValue] = {item.metric_name: item for item in BENCHMARKS}

INPUT_BENCHMARK_METRICS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "conversion_rate",
)


def benchmark_status(metric_name: str, value: float) -> str:
    """Compare a value with its industry benchmark and return a status label."""
    benchmark = BENCHMARKS_BY_NAME.get(metric_name)
    if benchmark is None:
        return "N/A"
    if benchmark.higher_is_better:
        return "OK" if value >= benchmark.industry_value else "BELOW BENCHMARK"
    return "OK" if value <= benchmark.industry_value else "ABOVE BENCHMARK"


def validate_project(project: Project) -> List[str]:
    """Run range checks, logical consistency checks and benchmark comparisons.

    Returns a list of messages. Messages starting with ``ERROR:`` are violations
    of range or structural rules; messages starting with ``WARNING:`` are
    consistency prompts or benchmark deviations. An empty list means no issues.
    """
    issues: List[str] = []

    if not project.name.strip():
        issues.append("ERROR: store name must not be empty.")
    for label in ("city", "area", "business_circle_type"):
        if not str(getattr(project, label)).strip():
            issues.append(f"WARNING: {label} is empty.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.parameter_name)
        if not rule.check(value):
            issues.append(
                f"ERROR: {rule.parameter_name}={value} is outside the range "
                f"[{rule.min_value}, {rule.max_value}]."
            )

    if not project.categories:
        issues.append("ERROR: at least one category is required.")
    else:
        for category, ratio in project.categories.items():
            if not category.strip():
                issues.append("ERROR: category name must not be empty.")
            if not CATEGORY_RATIO_RULE.check(ratio):
                issues.append(f"ERROR: category '{category}' ratio {ratio} must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            issues.append(f"ERROR: category proportions sum to {total:.2%}, expected 100%.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        issues.append(
            f"WARNING: variable cost ratios add up to {variable_ratio:.0%} of revenue; "
            "the store is unlikely to be profitable."
        )
    if project.initial_investment == 0:
        issues.append("WARNING: initial investment is zero; payback cannot be meaningful.")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        issues.append("WARNING: conversion rate is zero; no orders will be forecast.")

    for metric in INPUT_BENCHMARK_METRICS:
        value = getattr(project, metric)
        status = benchmark_status(metric, value)
        if status != "OK":
            benchmark = BENCHMARKS_BY_NAME[metric]
            issues.append(
                f"WARNING: {metric}={value:.2%} is {status.lower()} "
                f"(industry value {benchmark.industry_value:.2%})."
            )

    return issues


def has_errors(issues: List[str]) -> bool:
    """Return True when any message in ``issues`` is an error."""
    return any(message.startswith("ERROR") for message in issues)
