"""Parameter validation: range checks, logical consistency prompts and benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, List, Optional

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "tourist",
    "university",
    "transit",
    "mixed",
)


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for a single metric."""

    metric_name: str
    min_value: Optional[float]
    max_value: Optional[float]
    benchmark_value: Optional[float] = None


VALIDATION_RULES = (
    ValidationRule("avg_item_price", 5.0, 500.0, 35.0),
    ValidationRule("daily_customers", 0.0, 100000.0, 1200.0),
    ValidationRule("conversion_rate", 0.0, 1.0, 0.12),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.8, 0.32),
    ValidationRule("packaging_cost_ratio", 0.0, 0.2, 0.05),
    ValidationRule("monthly_rent", 0.0, 1000000.0, 15000.0),
    ValidationRule("monthly_labor_cost", 0.0, 1000000.0, 30000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, 3000.0),
    ValidationRule("commission_rate", 0.0, 0.5, 0.18),
    ValidationRule("platform_fee_rate", 0.0, 0.3, 0.06),
    ValidationRule("initial_investment", 0.0, 10000000.0, 300000.0),
    ValidationRule("longitude", -180.0, 180.0, None),
    ValidationRule("latitude", -90.0, 90.0, None),
    ValidationRule("subsidy_rate", 0.0, 0.5, 0.05),
    ValidationRule("price_elasticity", 0.0, 5.0, 1.5),
    ValidationRule("category_influence", 0.0, 5.0, 1.0),
)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _check_range(metric: str, value: float, rule: ValidationRule, messages: List[str]) -> None:
    low = rule.min_value
    high = rule.max_value
    if (low is not None and value < low) or (high is not None and value > high):
        messages.append(
            f"[ERROR] {metric} = {value} is outside the allowed range "
            f"[{low}, {high}]."
        )
        return
    benchmark = rule.benchmark_value
    if benchmark and abs(value - benchmark) / abs(benchmark) > 0.5:
        messages.append(
            f"[BENCHMARK] {metric} = {value} deviates more than 50% from the "
            f"industry benchmark {benchmark}."
        )


def validate_project(project: Any) -> List[str]:
    """Validate a project-like object and return human readable messages.

    Messages are prefixed with [ERROR], [WARNING] or [BENCHMARK].
    An empty list means no issues were found.
    """
    messages: List[str] = []

    for text_field in ("name", "city", "area", "business_circle_type"):
        if not str(getattr(project, text_field, "") or "").strip():
            messages.append(f"[ERROR] {text_field} must not be empty.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.metric_name, None)
        if not _is_number(value):
            if rule.metric_name in ("subsidy_rate", "price_elasticity", "category_influence"):
                continue
            messages.append(f"[ERROR] {rule.metric_name} must be a finite number.")
            continue
        _check_range(rule.metric_name, float(value), rule, messages)

    # Logical consistency checks
    ingredient = getattr(project, "ingredient_cost_ratio", None)
    packaging = getattr(project, "packaging_cost_ratio", None)
    commission = getattr(project, "commission_rate", None)
    platform = getattr(project, "platform_fee_rate", None)
    if all(_is_number(v) for v in (ingredient, packaging, commission, platform)):
        ratio_sum = float(ingredient) + float(packaging) + float(commission) + float(platform)
        if ratio_sum >= 1.0:
            messages.append(
                f"[ERROR] Variable cost ratios total {ratio_sum:.2%}, which leaves no "
                "contribution margin."
            )
        elif ratio_sum > 0.7:
            messages.append(
                f"[WARNING] Variable cost ratios total {ratio_sum:.2%}; margins will be thin."
            )

    conversion = getattr(project, "conversion_rate", None)
    if _is_number(conversion) and conversion > 0.5:
        messages.append(
            f"[WARNING] In-store conversion rate {conversion:.2%} is unusually high."
        )

    circle = str(getattr(project, "business_circle_type", "") or "").strip().lower()
    if circle and circle not in KNOWN_BUSINESS_CIRCLE_TYPES:
        messages.append(
            f"[WARNING] Business district type '{circle}' is not a known type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}); default exposure factor is used."
        )

    categories = getattr(project, "categories", None)
    if not isinstance(categories, dict) or not categories:
        messages.append("[WARNING] No category proportions have been defined.")
    else:
        if any((not _is_number(v)) or v < 0 for v in categories.values()):
            messages.append("[ERROR] Category proportions must be non-negative numbers.")
        else:
            total = sum(float(v) for v in categories.values())
            if abs(total - 1.0) > 0.01:
                messages.append(
                    f"[WARNING] Category proportions sum to {total:.2%}; expected 100%."
                )

    return messages
