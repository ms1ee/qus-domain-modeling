"""Parameter range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Numeric range rule for a project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class Benchmark:
    """Industry reference value for a key metric (upper bound unless noted)."""

    metric_name: str
    reference_value: float


VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "longitude must be within [-180, 180]"),
    ValidationRule("latitude", -90.0, 90.0, "latitude must be within [-90, 90]"),
    ValidationRule("avg_item_price", 1.0, 1000.0, "average item price is implausible"),
    ValidationRule("daily_customers", 0.0, 100000.0, "daily customer traffic is implausible"),
    ValidationRule("conversion_rate", 0.0, 1.0, "in-store conversion rate must be a fraction"),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "ingredient cost ratio must be a fraction"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "packaging cost ratio is implausible"),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "monthly rent is implausible"),
    ValidationRule("monthly_labor_cost", 0.0, 100000000.0, "monthly labor cost is implausible"),
    ValidationRule("monthly_marketing_cost", 0.0, 10000000.0, "monthly marketing cost is implausible"),
    ValidationRule("commission_rate", 0.0, 0.5, "commission rate is implausible"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "platform fee rate is implausible"),
    ValidationRule("initial_investment", 0.0, 100000000.0, "initial investment is implausible"),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "platform subsidy rate must be within [0, 0.5]"),
    ValidationRule("price_elasticity", 0.0, 5.0, "price elasticity coefficient must be within [0, 5]"),
    ValidationRule("category_influence", 0.1, 3.0, "category influence factor must be within [0.1, 3]"),
)

BENCHMARKS: Dict[str, Benchmark] = {
    "ingredient_cost_ratio": Benchmark("Ingredient cost ratio", 0.35),
    "packaging_cost_ratio": Benchmark("Packaging cost ratio", 0.06),
    "commission_rate": Benchmark("Delivery commission rate", 0.18),
    "platform_fee_rate": Benchmark("Platform fee rate", 0.01),
    "channel_cost_ratio": Benchmark("Commission plus platform fee (share of price)", 0.20),
    "rent_to_revenue": Benchmark("Rent as share of revenue", 0.12),
    "labor_to_revenue": Benchmark("Labor as share of revenue", 0.25),
    "marketing_to_revenue": Benchmark("Marketing as share of revenue", 0.05),
    "conversion_rate_min": Benchmark("Minimum in-store conversion rate", 0.25),
    "gross_margin_min": Benchmark("Minimum gross profit margin (%)", 50.0),
    "payback_months_max": Benchmark("Maximum payback period (months)", 36.0),
}


def benchmark_value(key: str) -> float:
    """Return the reference value of a benchmark."""
    return BENCHMARKS[key].reference_value


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors are range violations that must be
    fixed before running analysis; warnings are logical-consistency prompts and
    benchmark comparisons.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("store name must not be empty")

    for rule in VALIDATION_RULES:
        raw = getattr(project, rule.field_name, None)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            errors.append(f"{rule.field_name}: '{raw}' is not a number")
            continue
        if not (rule.min_value <= value <= rule.max_value):
            errors.append(
                f"{rule.field_name}={value} outside [{rule.min_value}, {rule.max_value}]: {rule.message}"
            )

    if not project.categories:
        errors.append("at least one category proportion is required")
    else:
        for name, ratio in project.categories.items():
            if not (0.0 <= float(ratio) <= 1.0):
                errors.append(f"category '{name}' proportion {ratio} must be within [0, 1]")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"category proportions sum to {total:.2f}, expected 1.00 (they will be normalized)"
            )

    if project.daily_customers == 0:
        warnings.append("daily customer traffic is zero; the forecast will be zero")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0")
    if project.conversion_rate > 0.6:
        warnings.append("in-store conversion rate above 60% is unusually high")
    if project.commission_rate + project.platform_fee_rate > 0.35:
        warnings.append("combined commission and platform fee above 35% is unusually high")
    if not project.city or not project.area:
        warnings.append("city or region is missing; geographic details are incomplete")

    for key in ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate"):
        value = float(getattr(project, key, 0.0) or 0.0)
        ref = benchmark_value(key)
        if value > ref:
            warnings.append(
                f"{BENCHMARKS[key].metric_name} {value:.2%} exceeds industry benchmark {ref:.2%}"
            )

    return errors, warnings
