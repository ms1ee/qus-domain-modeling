"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for one numeric parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    benchmark_value: float


_RULE_LIST = (
    ValidationRule("longitude", -180.0, 180.0, 0.0),
    ValidationRule("latitude", -90.0, 90.0, 0.0),
    ValidationRule("avg_item_price", 5.0, 500.0, 45.0),
    ValidationRule("daily_customers", 0.0, 20000.0, 3000.0),
    ValidationRule("conversion_rate", 0.0, 1.0, 0.15),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.70, 0.32),
    ValidationRule("packaging_cost_ratio", 0.0, 0.20, 0.05),
    ValidationRule("monthly_rent", 0.0, 1_000_000.0, 30000.0),
    ValidationRule("monthly_labor_cost", 0.0, 2_000_000.0, 60000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 500_000.0, 8000.0),
    ValidationRule("commission_rate", 0.0, 0.20, 0.01),
    ValidationRule("platform_fee_rate", 0.0, 0.30, 0.18),
    ValidationRule("initial_investment", 0.0, 20_000_000.0, 800_000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.50, 0.05),
    ValidationRule("price_elasticity", 0.0, 5.0, 1.5),
    ValidationRule("category_influence_factor", 0.5, 1.5, 1.0),
)

VALIDATION_RULES: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in _RULE_LIST}

# Parameters for which an industry benchmark comparison is meaningless.
BENCHMARK_EXCLUDED = {"longitude", "latitude"}

BENCHMARK_TOLERANCE = 0.5


def check_value(parameter: str, value: float) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range."""
    rule = VALIDATION_RULES.get(parameter)
    if rule is None:
        return None
    if value < rule.min_value or value > rule.max_value:
        return (
            f"{parameter} must be between {rule.min_value:g} and {rule.max_value:g} "
            f"(got {value:g})"
        )
    return None


def benchmark_warning(parameter: str, value: float) -> Optional[str]:
    """Return a notice if ``value`` deviates strongly from the benchmark."""
    rule = VALIDATION_RULES.get(parameter)
    if rule is None or parameter in BENCHMARK_EXCLUDED or rule.benchmark_value == 0:
        return None
    deviation = abs(value - rule.benchmark_value) / abs(rule.benchmark_value)
    if deviation > BENCHMARK_TOLERANCE:
        return (
            f"{parameter} = {value:g} deviates {deviation:.0%} from the industry "
            f"benchmark {rule.benchmark_value:g}"
        )
    return None


def validate_project(project) -> List[str]:
    """Run range checks, benchmark comparisons and logical consistency checks.

    Returns a list of human-readable messages prefixed with ``Error:``,
    ``Warning:`` or ``Notice:``. An empty list means no issues were found.
    """
    messages: List[str] = []

    for name in VALIDATION_RULES:
        value = getattr(project, name, None)
        if value is None:
            continue
        value = float(value)
        error = check_value(name, value)
        if error:
            messages.append(f"Error: {error}")
            continue
        notice = benchmark_warning(name, value)
        if notice:
            messages.append(f"Notice: {notice}")

    categories = getattr(project, "categories", {}) or {}
    if categories:
        total = sum(float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            messages.append(
                f"Warning: category proportions sum to {total:.2f}, expected 1.00; "
                "they will be normalised in the forecast."
            )

    variable_total = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_total >= 1.0:
        messages.append(
            "Error: ingredient, packaging, commission and platform fee ratios add up to "
            f"{variable_total:.0%} or more of revenue; the store can never be profitable."
        )

    if float(project.daily_customers) > 0 and float(project.conversion_rate) <= 0:
        messages.append("Warning: daily customers are given but conversion rate is zero; no orders will be forecast.")

    if float(project.avg_item_price) <= 0:
        messages.append("Warning: average item price is zero; revenue cannot be forecast.")

    if float(project.initial_investment) <= 0:
        messages.append("Notice: initial investment is zero; payback period is reported as 0 months.")

    return messages
