"""Input validation, benchmark values and logical consistency checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

DEVIATION_WARNING_RATIO = 0.5
CATEGORY_SUM_TOLERANCE = 0.01


@dataclass(frozen=True)
class ValidationRule:
    """Valid range and industry benchmark for one project metric."""

    metric_name: str
    min_value: float
    max_value: float
    benchmark_value: float
    unit: str
    label: str


VALIDATION_RULES: Dict[str, ValidationRule] = {
    rule.metric_name: rule
    for rule in (
        ValidationRule("longitude", -180.0, 180.0, 0.0, "deg", "Longitude"),
        ValidationRule("latitude", -90.0, 90.0, 0.0, "deg", "Latitude"),
        ValidationRule("avg_item_price", 5.0, 500.0, 45.0, "CNY", "Average item price"),
        ValidationRule("daily_customers", 50.0, 20000.0, 3000.0, "people/day", "Daily customer traffic"),
        ValidationRule("conversion_rate", 0.01, 0.50, 0.15, "", "In-store conversion rate"),
        ValidationRule("ingredient_cost_ratio", 0.10, 0.60, 0.30, "", "Ingredient cost ratio"),
        ValidationRule("packaging_cost_ratio", 0.0, 0.15, 0.05, "", "Packaging cost ratio"),
        ValidationRule("monthly_rent", 0.0, 300000.0, 25000.0, "CNY/month", "Monthly rent"),
        ValidationRule("monthly_labor_cost", 0.0, 500000.0, 60000.0, "CNY/month", "Monthly labor cost"),
        ValidationRule("monthly_marketing_cost", 0.0, 200000.0, 8000.0, "CNY/month", "Monthly marketing cost"),
        ValidationRule("commission_rate", 0.0, 0.30, 0.15, "", "Platform commission rate"),
        ValidationRule("platform_fee_rate", 0.0, 0.10, 0.02, "", "Payment/service fee rate"),
        ValidationRule("initial_investment", 0.0, 5000000.0, 800000.0, "CNY", "Initial investment"),
        ValidationRule("subsidy_rate", 0.0, 0.50, 0.05, "", "Platform subsidy rate"),
        ValidationRule("price_elasticity", 0.5, 3.0, 1.5, "", "Price elasticity coefficient"),
        ValidationRule("category_influence_factor", 0.5, 2.0, 1.0, "", "Category influence factor"),
    )
}


def _fmt(value: float) -> str:
    return f"{value:g}"


def parse_number(text: str) -> float:
    """Parse a number; accepts a trailing % sign (15% -> 0.15)."""
    raw = str(text).strip()
    if raw.endswith("%"):
        return float(raw[:-1].strip()) / 100.0
    return float(raw)


def parse_categories(text: str) -> Dict[str, float]:
    """Parse 'Name:ratio, Name:ratio' into a dictionary.

    Accepts commas or semicolons as separators and ':' or '=' as the
    name/ratio delimiter. Raises ValueError on malformed input.
    """
    result: Dict[str, float] = {}
    for part in re.split(r"[,;\uff0c\uff1b]", str(text)):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2 or not pieces[0].strip():
            raise ValueError(f"cannot parse category entry '{part}', use name:ratio")
        result[pieces[0].strip()] = parse_number(pieces[1])
    if not result:
        raise ValueError("at least one category is required")
    return result


def check_categories(categories: Dict[str, float]) -> List[str]:
    """Return error messages for an invalid category structure."""
    errors: List[str] = []
    if not categories:
        return ["At least one category is required."]
    for name, ratio in categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"Category '{name}' ratio {_fmt(ratio)} must be between 0 and 1.")
    total = sum(categories.values())
    if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
        errors.append(f"Category ratios must sum to 1.0 (current sum {total:.3f}).")
    return errors


def get_rule(metric: str) -> Optional[ValidationRule]:
    return VALIDATION_RULES.get(metric)


def check_range(metric: str, value: float) -> Optional[str]:
    """Return an error message if the value is outside the valid range."""
    rule = VALIDATION_RULES.get(metric)
    if rule is None:
        return None
    if not rule.min_value <= float(value) <= rule.max_value:
        unit = f" {rule.unit}" if rule.unit else ""
        return (
            f"{rule.label} must be between {_fmt(rule.min_value)} and "
            f"{_fmt(rule.max_value)}{unit}."
        )
    return None


def benchmark_hint(metric: str) -> str:
    """Human-readable range and benchmark for prompts."""
    rule = VALIDATION_RULES.get(metric)
    if rule is None:
        return ""
    text = f"range {_fmt(rule.min_value)}-{_fmt(rule.max_value)}"
    if rule.benchmark_value > 0:
        text += f", industry benchmark {_fmt(rule.benchmark_value)}"
    return text


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    # Imported lazily to keep core independent of analysis at import time.
    from ..analysis.prediction_engine import predict_daily_orders

    errors: List[str] = []
    warnings: List[str] = []

    for attr, label in (
        ("name", "Project name"),
        ("city", "City"),
        ("area", "Region"),
        ("business_circle_type", "Business district type"),
    ):
        if not str(getattr(project, attr, "")).strip():
            errors.append(f"{label} is required.")

    for metric, rule in VALIDATION_RULES.items():
        value = float(getattr(project, metric))
        message = check_range(metric, value)
        if message:
            errors.append(message)
            continue
        if rule.benchmark_value > 0:
            deviation = abs(value - rule.benchmark_value) / rule.benchmark_value
            if deviation > DEVIATION_WARNING_RATIO:
                warnings.append(
                    f"{rule.label} {_fmt(value)} deviates {deviation * 100:.0f}% from "
                    f"the industry benchmark {_fmt(rule.benchmark_value)}."
                )

    errors.extend(check_categories(project.categories))

    # Logical consistency checks
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio * 100:.0f}% of sales; "
            "the store is unlikely to be profitable."
        )
    if project.platform_fee_rate > 0.0 and project.commission_rate == 0.0:
        warnings.append("Platform fee is set but platform commission is zero; please confirm.")

    prediction = predict_daily_orders(project)
    estimated_revenue = prediction["predicted_daily_orders"] * 30 * prediction["avg_item_price"]
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if prediction["predicted_daily_orders"] <= 0:
        warnings.append("Predicted daily orders are zero; check traffic and conversion inputs.")
    elif fixed_costs > 0.7 * estimated_revenue:
        warnings.append(
            "Rent, labor and marketing exceed 70% of the estimated monthly revenue; "
            "check cost inputs against the forecast traffic."
        )
    return errors, warnings
