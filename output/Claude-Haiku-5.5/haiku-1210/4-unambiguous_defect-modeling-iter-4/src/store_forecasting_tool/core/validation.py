"""Range checks, logical consistency prompts and industry benchmark comparison."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ValidationRule:
    metric_name: str
    min_value: float
    max_value: float
    consistency_prompt: str = ""


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    source: str


VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("longitude", -180.0, 180.0, "Longitude must lie between -180 and 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must lie between -90 and 90 degrees."),
    ValidationRule("avg_item_price", 1.0, 500.0,
                   "Check the average item price (CNY per order); typical chain values are 15-80."),
    ValidationRule("daily_customers", 0.0, 100000.0,
                   "Daily exposure should be consistent with the business district's foot traffic."),
    ValidationRule("conversion_rate", 0.0, 1.0,
                   "Order conversion above 60% is rarely sustainable."),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0,
                   "Ingredient cost ratio is a share of the item price."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5,
                   "Packaging cost ratio is a share of the item price."),
    ValidationRule("monthly_rent", 0.0, 1000000.0, "Monthly rent in CNY."),
    ValidationRule("monthly_labor_cost", 0.0, 1000000.0, "Monthly labor cost in CNY."),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, "Monthly marketing cost in CNY."),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate is a share of revenue."),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate is a share of revenue."),
    ValidationRule("initial_investment", 0.0, 100000000.0, "Initial investment in CNY."),
]

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "ingredient_cost_ratio": BenchmarkValue(
        "ingredient_cost_ratio", 0.30, "Chain restaurant norm: 28%-35% of menu price"),
    "packaging_cost_ratio": BenchmarkValue(
        "packaging_cost_ratio", 0.04, "Chain takeaway norm: 3%-5% of menu price"),
    "commission_rate": BenchmarkValue(
        "commission_rate", 0.05, "Typical in-store payment and channel commission: 3%-6%"),
    "platform_fee_rate": BenchmarkValue(
        "platform_fee_rate", 0.18, "Delivery platform commission: 15%-25% of order value"),
    "conversion_rate": BenchmarkValue(
        "conversion_rate", 0.30, "Typical order conversion of store visitors: 25%-35%"),
}

RULE_INDEX: Dict[str, ValidationRule] = {rule.metric_name: rule for rule in VALIDATION_RULES}
VARIABLE_RATIO_KEYS = ("ingredient_cost_ratio", "packaging_cost_ratio",
                       "commission_rate", "platform_fee_rate")
BENCHMARK_TOLERANCE = 0.5


def check_range(metric_name: str, value: Optional[float]) -> Optional[str]:
    """Return an error message if the value is outside its allowed range, else None."""
    rule = RULE_INDEX.get(metric_name)
    if rule is None:
        return None
    if value is None:
        return f"{metric_name} is missing."
    if not (rule.min_value <= float(value) <= rule.max_value):
        return (f"{metric_name}={value} is outside [{rule.min_value}, {rule.max_value}]. "
                f"{rule.consistency_prompt}").strip()
    return None


def validate_values(values: Dict[str, Any]) -> Dict[str, List[str]]:
    """Run range checks, consistency prompts and benchmark comparisons.

    Returns a dict with the keys "errors", "warnings" and "benchmark_notes".
    """
    errors: List[str] = []
    warnings: List[str] = []
    notes: List[str] = []

    for metric in RULE_INDEX:
        if metric not in values:
            continue
        message = check_range(metric, values[metric])
        if message:
            errors.append(message)

    categories = values.get("categories") or {}
    if categories:
        for name, ratio in categories.items():
            if not 0.0 <= float(ratio) <= 1.0:
                errors.append(f"Category '{name}' proportion {ratio} is outside [0, 1].")
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.1%}, expected 100%.")
    else:
        warnings.append("No category composition given; a default category match score is used.")

    variable_ratio = sum(float(values.get(key) or 0.0) for key in VARIABLE_RATIO_KEYS)
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios sum to {variable_ratio:.1%}; contribution margin is nearly zero.")

    if float(values.get("conversion_rate") or 0.0) > 0 and float(values.get("daily_customers") or 0.0) == 0:
        warnings.append("Order conversion is positive but daily exposure is zero.")

    if float(values.get("initial_investment") or 0.0) == 0:
        warnings.append("Initial investment is zero; the payback period is reported as 0 months.")

    for key, bench in BENCHMARKS.items():
        if key not in values or values[key] is None or bench.value <= 0:
            continue
        current = float(values[key])
        deviation = (current - bench.value) / bench.value
        if abs(deviation) > BENCHMARK_TOLERANCE:
            notes.append(
                f"{key} = {current:.2%} deviates {deviation:+.0%} from the benchmark "
                f"{bench.value:.2%} ({bench.source}).")

    return {"errors": errors, "warnings": warnings, "benchmark_notes": notes}
