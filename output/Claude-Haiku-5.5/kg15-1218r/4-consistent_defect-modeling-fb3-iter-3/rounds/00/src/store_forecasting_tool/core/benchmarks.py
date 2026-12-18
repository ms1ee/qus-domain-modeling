"""Industry benchmark values and validation rules for input parameters."""

from dataclasses import dataclass
from typing import Dict

INDUSTRY_SOURCE = "Chain restaurant industry reference (typical range)"


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    source: str


@dataclass(frozen=True)
class ValidationRule:
    parameter_name: str
    min_value: float
    max_value: float
    message: str


BENCHMARKS: Dict[str, BenchmarkValue] = {
    b.metric_name: b
    for b in [
        BenchmarkValue("ingredient_cost_ratio", 0.32, INDUSTRY_SOURCE),
        BenchmarkValue("packaging_cost_ratio", 0.04, INDUSTRY_SOURCE),
        BenchmarkValue("commission_rate", 0.18, INDUSTRY_SOURCE),
        BenchmarkValue("platform_fee_rate", 0.03, INDUSTRY_SOURCE),
        BenchmarkValue("conversion_rate", 0.30, INDUSTRY_SOURCE),
        BenchmarkValue("avg_item_price", 35.0, INDUSTRY_SOURCE),
        BenchmarkValue("labor_cost_ratio", 0.22, INDUSTRY_SOURCE),
        BenchmarkValue("rent_cost_ratio", 0.10, INDUSTRY_SOURCE),
        BenchmarkValue("marketing_cost_ratio", 0.05, INDUSTRY_SOURCE),
        BenchmarkValue("gross_profit_margin", 0.60, INDUSTRY_SOURCE),
        BenchmarkValue("net_profit_margin", 0.10, INDUSTRY_SOURCE),
        BenchmarkValue("payback_period_months", 24.0, INDUSTRY_SOURCE),
    ]
}

VALIDATION_RULES: Dict[str, ValidationRule] = {
    r.parameter_name: r
    for r in [
        ValidationRule("avg_item_price", 5.0, 500.0, "average item price should be a plausible menu price"),
        ValidationRule("daily_customers", 10.0, 20000.0, "daily passing customers out of plausible range"),
        ValidationRule("conversion_rate", 0.0, 1.0, "conversion rate must be a share between 0 and 1"),
        ValidationRule("ingredient_cost_ratio", 0.05, 0.70, "ingredient cost ratio out of plausible range"),
        ValidationRule("packaging_cost_ratio", 0.0, 0.20, "packaging cost ratio out of plausible range"),
        ValidationRule("monthly_rent", 0.0, 1000000.0, "monthly rent out of plausible range"),
        ValidationRule("monthly_labor_cost", 0.0, 1000000.0, "monthly labor cost out of plausible range"),
        ValidationRule("monthly_marketing_cost", 0.0, 500000.0, "monthly promotional cost out of plausible range"),
        ValidationRule("commission_rate", 0.0, 0.40, "platform commission rate out of plausible range"),
        ValidationRule("platform_fee_rate", 0.0, 0.30, "platform service fee rate out of plausible range"),
        ValidationRule("initial_investment", 0.0, 10000000.0, "initial investment out of plausible range"),
        ValidationRule("subsidy_rate", 0.0, 0.50, "platform subsidy rate out of plausible range"),
        ValidationRule("price_elasticity", 0.0, 5.0, "price elasticity coefficient out of plausible range"),
        ValidationRule("category_influence_factor", 0.5, 2.0, "category influence factor out of plausible range"),
        ValidationRule("longitude", -180.0, 180.0, "longitude must be within [-180, 180]"),
        ValidationRule("latitude", -90.0, 90.0, "latitude must be within [-90, 90]"),
    ]
}
