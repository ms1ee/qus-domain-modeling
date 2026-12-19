"""Input validation rules, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Tuple

FORBIDDEN_NAME_CHARS = set('/\\:*?"<>|')

KNOWN_CIRCLE_TYPES: Tuple[str, ...] = (
    "commercial",
    "business district",
    "office",
    "mall",
    "tourist",
    "transport hub",
    "university",
    "community",
    "residential",
)


@dataclass(frozen=True)
class ValidationRule:
    """Range check for a single numeric project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str

    def check(self, value: Any) -> Optional[str]:
        """Return an error message if the value is invalid, otherwise None."""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return f"{self.field_name}: must be a number"
        if math.isnan(number) or number < self.min_value or number > self.max_value:
            return (
                f"{self.field_name}: {self.message} "
                f"(allowed {self.min_value:g} to {self.max_value:g}, got {value})"
            )
        return None


VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "longitude out of range"),
    ValidationRule("latitude", -90.0, 90.0, "latitude out of range"),
    ValidationRule("avg_item_price", 0.01, 1000.0, "average item price out of range"),
    ValidationRule("daily_customers", 0.0, 100000.0, "daily customer flow out of range"),
    ValidationRule("conversion_rate", 0.0, 1.0, "order conversion rate must be a fraction"),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9, "ingredient cost ratio out of range"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "packaging cost ratio out of range"),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "monthly rent out of range"),
    ValidationRule("monthly_labor_cost", 0.0, 50000000.0, "monthly labor cost out of range"),
    ValidationRule("monthly_marketing_cost", 0.0, 10000000.0, "monthly marketing cost out of range"),
    ValidationRule("commission_rate", 0.0, 0.5, "commission rate out of range"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "platform fee rate out of range"),
    ValidationRule("initial_investment", 0.0, 1000000000.0, "initial investment out of range"),
    ValidationRule("operating_days", 1.0, 31.0, "operating days per month out of range"),
    ValidationRule("subsidy_rate", 0.0, 0.5, "platform subsidy rate out of range"),
    ValidationRule("price_elasticity", 0.0, 5.0, "price elasticity coefficient out of range"),
    ValidationRule("category_influence_factor", 0.5, 1.5, "category influence factor out of range"),
)

RULES_BY_FIELD: Dict[str, ValidationRule] = {rule.field_name: rule for rule in VALIDATION_RULES}


@dataclass(frozen=True)
class Benchmark:
    """Industry reference value for a critical metric."""

    metric_name: str
    value: float
    source: str


BENCHMARKS: Dict[str, Benchmark] = {
    b.metric_name: b
    for b in (
        Benchmark("gross_profit_margin", 60.0, "Indicative chain-restaurant reference (%)"),
        Benchmark("ingredient_cost_ratio", 0.32, "Indicative chain-restaurant reference (share of price)"),
        Benchmark("labor_cost_ratio", 0.25, "Indicative chain-restaurant reference (share of revenue)"),
        Benchmark("rent_cost_ratio", 0.10, "Indicative chain-restaurant reference (share of revenue)"),
        Benchmark("conversion_rate", 0.70, "Indicative order conversion reference"),
        Benchmark("channel_fee_ratio", 0.25, "Indicative commission plus platform fee reference"),
        Benchmark("payback_period_months", 24.0, "Indicative investment payback reference (months)"),
    )
}

HIGHER_IS_BETTER = {"gross_profit_margin", "conversion_rate"}


def validate_ranges(values: Mapping[str, Any]) -> List[str]:
    """Run all range checks for the fields present in ``values``."""
    errors: List[str] = []
    for field_name, rule in RULES_BY_FIELD.items():
        if field_name in values:
            message = rule.check(values[field_name])
            if message:
                errors.append(message)
    return errors


def check_name(name: str) -> List[str]:
    """Validate a project / store name (used for file and chart names)."""
    errors: List[str] = []
    if not name or not str(name).strip():
        errors.append("name must not be empty")
    elif any(ch in FORBIDDEN_NAME_CHARS for ch in str(name)):
        errors.append("name must not contain any of / \\ : * ? \" < > |")
    return errors


def check_categories(categories: Mapping[str, Any]) -> List[str]:
    """Validate the three-level category composition (ratios must sum to 1)."""
    errors: List[str] = []
    if not categories:
        return ["at least one category is required"]
    total = 0.0
    for name, ratio in categories.items():
        if not str(name).strip():
            errors.append("category name must not be empty")
        try:
            value = float(ratio)
        except (TypeError, ValueError):
            errors.append(f"category '{name}': proportion must be a number")
            continue
        if value < 0 or value > 1:
            errors.append(f"category '{name}': proportion must be within 0 and 1")
        total += value
    if abs(total - 1.0) > 0.01:
        errors.append(f"category proportions must sum to 1 (current sum {total:.3f})")
    return errors


def benchmark_status(metric_name: str, value: float) -> str:
    """Describe how a value compares with its industry benchmark."""
    benchmark = BENCHMARKS.get(metric_name)
    if benchmark is None:
        return "no benchmark"
    if not math.isfinite(value):
        return "below benchmark" if metric_name in HIGHER_IS_BETTER else "above benchmark"
    if metric_name in HIGHER_IS_BETTER:
        return "meets benchmark" if value >= benchmark.value else "below benchmark"
    return "meets benchmark" if value <= benchmark.value else "above benchmark"


def consistency_warnings(project: Any) -> List[str]:
    """Return logical consistency prompts for a project (non-blocking)."""
    warnings: List[str] = []

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of price, leaving very little contribution margin."
        )
    if project.conversion_rate > 0.95:
        warnings.append("Order conversion rate above 95% is unusually high; please verify.")
    if project.subsidy_rate > 0 and project.price_elasticity == 0:
        warnings.append("Platform subsidy has no demand effect because the price elasticity is zero.")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are (0, 0); the location is probably not set.")
    if project.business_circle_type.strip().lower() not in KNOWN_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a recognised type; "
            "default exposure factor will be used."
        )
    if project.categories:
        top_share = max(project.categories.values()) / max(sum(project.categories.values()), 1e-9)
        if top_share > 0.8:
            warnings.append("A single category accounts for over 80% of sales; consider diversifying the menu.")

    rough_revenue = (
        project.avg_item_price
        * project.daily_customers
        * 0.3
        * project.conversion_rate
        * project.operating_days
    )
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if rough_revenue > 0 and fixed_costs > rough_revenue:
        warnings.append(
            "Fixed costs appear to exceed a rough revenue estimate; check rent, labor and traffic inputs."
        )
    return warnings
