"""Range checks, logical consistency prompts and industry benchmark values."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    parameterName: str
    minValue: float
    maxValue: float
    consistencyPrompt: str


@dataclass(frozen=True)
class BenchmarkValue:
    metricName: str
    industryValue: float
    unit: str


VALIDATION_RULES: Dict[str, ValidationRule] = {
    r.parameterName: r
    for r in [
        ValidationRule("longitude", -180.0, 180.0,
                       "Longitude must be within [-180, 180] degrees."),
        ValidationRule("latitude", -90.0, 90.0,
                       "Latitude must be within [-90, 90] degrees."),
        ValidationRule("avg_item_price", 5.0, 500.0,
                       "Average item price should match the menu price level of the district."),
        ValidationRule("daily_customers", 1.0, 20000.0,
                       "Daily exposure customers should reflect measured passenger flow."),
        ValidationRule("conversion_rate", 0.05, 1.0,
                       "Order conversion rate is a share between 0 and 1 (benchmark about 0.6)."),
        ValidationRule("ingredient_cost_ratio", 0.10, 0.60,
                       "Ingredient ratios above 45% leave little room for labor and rent."),
        ValidationRule("packaging_cost_ratio", 0.0, 0.15,
                       "Packaging ratio is usually between 2% and 5% of price."),
        ValidationRule("monthly_rent", 0.0, 500000.0,
                       "Monthly rent should be consistent with the store area and district."),
        ValidationRule("monthly_labor_cost", 0.0, 1000000.0,
                       "Labor cost should match the planned staffing level."),
        ValidationRule("monthly_marketing_cost", 0.0, 500000.0,
                       "Marketing spend should be a small share of revenue."),
        ValidationRule("commission_rate", 0.0, 0.30,
                       "Sales commission rate is usually below 20%."),
        ValidationRule("platform_fee_rate", 0.0, 0.50,
                       "Delivery platform fees are usually between 10% and 25%."),
        ValidationRule("initial_investment", 0.0, 10000000.0,
                       "Initial investment should cover decoration, equipment and deposits."),
    ]
}

BENCHMARKS: Dict[str, BenchmarkValue] = {
    b.metricName: b
    for b in [
        BenchmarkValue("gross_profit_margin", 65.0, "%"),
        BenchmarkValue("ingredient_cost_ratio", 0.30, "ratio"),
        BenchmarkValue("packaging_cost_ratio", 0.03, "ratio"),
        BenchmarkValue("conversion_rate", 0.60, "ratio"),
        BenchmarkValue("rent_to_revenue", 0.10, "ratio"),
        BenchmarkValue("labor_to_revenue", 0.25, "ratio"),
        BenchmarkValue("channel_fee_rate", 0.20, "ratio"),
        BenchmarkValue("payback_period", 18.0, "months"),
    ]
}

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "university",
    "residential",
    "tourist",
    "community",
    "transport hub",
)


def get_rule(parameter_name: str) -> Optional[ValidationRule]:
    """Return the validation rule of a parameter, or None."""
    return VALIDATION_RULES.get(parameter_name)


def check_parameter(parameter_name: str, value) -> Optional[str]:
    """Check a single value against its range.

    Returns an error message, or None when the value is acceptable.
    """
    rule = VALIDATION_RULES.get(parameter_name)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{parameter_name} must be a number."
    if number < rule.minValue or number > rule.maxValue:
        return (f"{parameter_name} must be between {rule.minValue:g} and "
                f"{rule.maxValue:g}. {rule.consistencyPrompt}")
    return None


def validate_project(project: Project) -> List[str]:
    """Validate ranges and logical consistency of a project.

    Returns a list of messages prefixed with [ERROR] or [WARN].
    """
    issues: List[str] = []

    for parameter in VALIDATION_RULES:
        message = check_parameter(parameter, getattr(project, parameter, None))
        if message:
            issues.append(f"[ERROR] {message}")

    if project.categories:
        for cname, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                issues.append(f"[ERROR] Category '{cname}' proportion {ratio} must be within [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            issues.append(f"[WARN] Category proportions sum to {total:.3f}; expected 1.0.")
    else:
        issues.append("[WARN] No category composition has been entered.")

    variable_sum = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                    + project.commission_rate + project.platform_fee_rate)
    if variable_sum >= 0.8:
        issues.append(f"[ERROR] Variable cost ratios sum to {variable_sum:.2f}; "
                      "the store cannot be profitable at this structure.")
    elif variable_sum >= 0.6:
        issues.append(f"[WARN] Variable cost ratios sum to {variable_sum:.2f}; margins are very thin.")

    if project.business_circle_type and \
            project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        issues.append(f"[WARN] Business district type '{project.business_circle_type}' is not a "
                      "standard type; exposure factor defaults to 1.0.")

    if project.longitude == 0 and project.latitude == 0:
        issues.append("[WARN] Store coordinates are not set (0, 0).")

    if project.initial_investment <= 0:
        issues.append("[WARN] Initial investment is zero; payback cannot be meaningfully assessed.")

    return issues


def benchmark_comparison(project: Project, analysis_results: Dict) -> List[str]:
    """Compare key metrics of the project with industry benchmark values."""
    from ..analysis.cost_analyzer import build_economics

    daily = float(analysis_results.get("predicted_daily_orders", 0.0))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))
    eco = build_economics(project, daily, price)
    revenue = eco["monthly_revenue"]
    lines: List[str] = []

    def compare(metric: str, actual: float) -> None:
        bm = BENCHMARKS[metric]
        direction = "above" if actual >= bm.industryValue else "below"
        lines.append(f"{metric}: {actual:.2f} ({direction} industry benchmark "
                     f"{bm.industryValue:g} {bm.unit})")

    compare("gross_profit_margin", eco["gross_profit_margin"])
    compare("ingredient_cost_ratio", eco["ingredient_cost_ratio_effective"])
    compare("packaging_cost_ratio", project.packaging_cost_ratio)
    compare("conversion_rate", project.conversion_rate)
    if revenue > 0:
        compare("rent_to_revenue", project.monthly_rent / revenue)
        compare("labor_to_revenue", project.monthly_labor_cost / revenue)
    compare("channel_fee_rate", eco["commission_ratio"] + eco["platform_fee_ratio_effective"])
    payback = analysis_results.get("payback_period_months")
    if payback is not None and float(payback) >= 0:
        compare("payback_period", float(payback))
    return lines
