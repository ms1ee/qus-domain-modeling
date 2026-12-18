"""Input range checks, logical consistency checks and benchmark comparison."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping

from ..config import BENCHMARKS
from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    metric_name: str
    min_value: float
    max_value: float
    message: str


VALIDATION_RULES: tuple = (
    ValidationRule("longitude", -180.0, 180.0, "longitude must be between -180 and 180"),
    ValidationRule("latitude", -90.0, 90.0, "latitude must be between -90 and 90"),
    ValidationRule("avg_item_price", 1.0, 500.0, "average item price must be 1-500 CNY"),
    ValidationRule("daily_customers", 0.0, 100000.0, "daily customer traffic must be 0-100000"),
    ValidationRule("conversion_rate", 0.0, 1.0, "conversion rate must be a fraction between 0 and 1"),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "ingredient cost ratio must be a fraction between 0 and 1"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "packaging cost ratio must be a fraction between 0 and 0.5"),
    ValidationRule("monthly_rent", 0.0, 1000000.0, "monthly rent must be 0-1000000 CNY"),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0, "monthly labor cost must be 0-10000000 CNY"),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, "monthly marketing cost must be 0-1000000 CNY"),
    ValidationRule("commission_rate", 0.0, 0.5, "commission rate must be a fraction between 0 and 0.5"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "platform fee rate must be a fraction between 0 and 0.5"),
    ValidationRule("initial_investment", 0.0, 100000000.0, "initial investment must be 0-100000000 CNY"),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "platform subsidy rate must be a fraction between 0 and 0.5"),
    ValidationRule("price_elasticity", 0.0, 5.0, "price elasticity coefficient must be 0-5"),
    ValidationRule("category_influence_factor", 0.1, 3.0, "category influence factor must be 0.1-3.0"),
)

_ILLEGAL_NAME_CHARS = set('\\/:*?"<>|')


def validate_project(project: Project) -> List[str]:
    """Return a list of range / hard validation error messages (empty if valid)."""
    errors: List[str] = []
    if not project.name.strip():
        errors.append("Project name is required.")
    elif any(ch in _ILLEGAL_NAME_CHARS for ch in project.name):
        errors.append("Project name contains illegal characters.")
    for rule in VALIDATION_RULES:
        value = getattr(project, rule.metric_name)
        if not (rule.min_value <= value <= rule.max_value):
            errors.append(f"{rule.metric_name}={value:g}: {rule.message}.")
    if not project.categories:
        errors.append("At least one category proportion is required.")
    for category, ratio in project.categories.items():
        if ratio < 0 or ratio > 1:
            errors.append(f"Category '{category}' proportion {ratio:g} must be between 0 and 1.")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency warnings (plausibility checks)."""
    warnings: List[str] = []
    if project.categories:
        total = sum(max(v, 0.0) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.1%}; they will be normalized to 100%."
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; little margin is left."
        )
    if project.conversion_rate > 0.6:
        warnings.append("In-store conversion rate above 60% is unusually high.")
    if project.daily_customers == 0 and project.conversion_rate > 0:
        warnings.append("Daily customer traffic is 0; no orders can be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be trivially short.")
    if project.platform_subsidy_rate > project.commission_rate + project.platform_fee_rate and project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate is high relative to platform charges.")
    return warnings


def compare_with_benchmarks(metrics: Mapping[str, float]) -> List[str]:
    """Compare metrics with industry benchmarks and return readable notes."""
    notes: List[str] = []
    for name, value in metrics.items():
        if value is None or name not in BENCHMARKS:
            continue
        benchmark, direction = BENCHMARKS[name]
        if name == "payback_period_months" and value < 0:
            notes.append(f"{name}: never pays back (benchmark {benchmark:g} months).")
            continue
        if direction == "higher":
            meets = value >= benchmark
        else:
            meets = value <= benchmark
        status = "meets" if meets else "misses"
        notes.append(
            f"{name}: {value:.4g} {status} benchmark {benchmark:g} ({direction} is better)."
        )
    return notes


def benchmark_metrics_for_project(project: Project) -> Dict[str, float]:
    """Raw project ratios that can be compared to benchmarks without forecasting."""
    return {
        "conversion_rate": project.conversion_rate,
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
    }
