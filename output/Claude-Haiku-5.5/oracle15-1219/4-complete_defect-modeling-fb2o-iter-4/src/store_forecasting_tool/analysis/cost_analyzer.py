"""Cost structure analysis, profit forecasting and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import Project, TieredCostRule
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
EQUIPMENT_SHARE = 0.4
SENSITIVITY_CHANGE = 0.10

TIERED_RULES: List[TieredCostRule] = [
    TieredCostRule(threshold_volume=6000.0, discount_rate=0.05, rule_type="ingredient_bulk"),
    TieredCostRule(threshold_volume=9000.0, discount_rate=0.10, rule_type="ingredient_bulk"),
    TieredCostRule(threshold_volume=8000.0, discount_rate=0.02, rule_type="delivery_subsidy"),
]

CATEGORY_PRICE_INDEX = {
    "drink": 0.35,
    "beverage": 0.35,
    "dessert": 0.50,
    "side": 0.50,
    "combo": 1.60,
    "set": 1.60,
}

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)


def apply_tiered_rules(monthly_orders: float, ingredient_ratio: float,
                       commission_rate: float) -> Tuple[float, float, List[str]]:
    """Apply volume-based cost tiers; returns adjusted ratios and applied rule notes."""
    applied: List[str] = []
    ingredient_rules = [r for r in TIERED_RULES
                        if r.rule_type == "ingredient_bulk" and monthly_orders >= r.threshold_volume]
    if ingredient_rules:
        best = max(ingredient_rules, key=lambda r: r.threshold_volume)
        ingredient_ratio = ingredient_ratio * (1.0 - best.discount_rate)
        applied.append(
            f"Bulk ingredient discount {best.discount_rate:.0%} (volume >= {best.threshold_volume:.0f})"
        )
    delivery_rules = [r for r in TIERED_RULES
                      if r.rule_type == "delivery_subsidy" and monthly_orders >= r.threshold_volume]
    if delivery_rules:
        best = max(delivery_rules, key=lambda r: r.threshold_volume)
        commission_rate = max(0.0, commission_rate - best.discount_rate)
        applied.append(
            f"Delivery subsidy: commission reduced by {best.discount_rate:.0%} "
            f"(volume >= {best.threshold_volume:.0f})"
        )
    return ingredient_ratio, commission_rate, applied


def _category_price_index(name: str) -> float:
    lowered = name.lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lowered:
            return index
    return 1.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly revenue, costs, margins, net profit and payback period.

    Monetary values are monthly CNY unless stated otherwise. A store that never
    pays back returns payback_period_months = float("inf") (never None).
    """
    price = float(prediction_results.get("effective_item_price", project.avg_item_price))
    daily_orders = max(0.0, float(prediction_results.get("average_daily_orders", 0.0)))
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ingredient_ratio, commission_rate, applied = apply_tiered_rules(
        monthly_orders, float(project.ingredient_cost_ratio), float(project.commission_rate)
    )
    packaging_ratio = float(project.packaging_cost_ratio)
    platform_fee_rate = float(project.platform_fee_rate)

    monthly_revenue = monthly_orders * price
    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * packaging_ratio
    commission_cost = monthly_revenue * commission_rate
    platform_fee_cost = monthly_revenue * platform_fee_rate
    monthly_variable = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    depreciation = float(project.initial_investment) * EQUIPMENT_SHARE / DEPRECIATION_MONTHS
    operating_fixed = (float(project.monthly_rent) + float(project.monthly_labor_cost)
                       + float(project.monthly_marketing_cost))
    monthly_fixed = operating_fixed + depreciation

    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    cash_flow = net_profit + depreciation

    cost_share = ingredient_ratio + packaging_ratio + commission_rate + platform_fee_rate
    contribution_per_order = price * (1.0 - cost_share)

    if float(project.initial_investment) <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = float(project.initial_investment) / cash_flow
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = float("inf")

    category_contributions = {}
    for name, proportion in project.categories.items():
        unit_price = price * _category_price_index(name)
        category_contributions[name] = round(unit_price * (1.0 - cost_share), 4)

    return {
        "predicted_daily_orders": round(daily_orders, 4),
        "avg_item_price": round(price, 4),
        "gross_profit_margin": round(gross_margin, 6),
        "net_profit": round(net_profit, 4),
        "payback_period_months": round(payback, 4) if math.isfinite(payback) else float("inf"),
        "monthly_revenue": round(monthly_revenue, 4),
        "monthly_variable_costs": round(monthly_variable, 4),
        "monthly_fixed_costs": round(monthly_fixed, 4),
        "monthly_depreciation": round(depreciation, 4),
        "cash_flow_monthly": round(cash_flow, 4),
        "contribution_per_order": round(contribution_per_order, 4),
        "break_even_daily_orders": (round(break_even_daily, 4)
                                    if math.isfinite(break_even_daily) else float("inf")),
        "applied_tiered_rules": applied,
        "category_unit_contributions": category_contributions,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project: Project, results: dict, ranking: Sequence[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net_profit = float(results["net_profit"])
    payback = results["payback_period_months"]
    margin = float(results["gross_profit_margin"])
    revenue = float(results.get("monthly_revenue", 0.0))

    if net_profit < 0:
        suggestions.append(
            "Monthly net profit is negative: raise order volume, improve the customer "
            "unit price or reduce fixed costs before opening."
        )
    if not math.isfinite(float(payback)):
        suggestions.append(
            "Cash flow is not positive, so the initial investment will not be recovered "
            "under the current assumptions."
        )
    elif float(payback) > BENCHMARKS["payback_period_months"].benchmark_value:
        suggestions.append(
            f"Payback period of {float(payback):.1f} months exceeds the "
            f"{BENCHMARKS['payback_period_months'].benchmark_value:.0f}-month benchmark; "
            "consider a lower initial investment or higher volume."
        )
    if margin < BENCHMARKS["gross_profit_margin"].benchmark_value:
        suggestions.append(
            f"Gross profit margin of {margin:.1%} is below the "
            f"{BENCHMARKS['gross_profit_margin'].benchmark_value:.0%} benchmark; negotiate "
            "ingredient purchasing or revisit menu pricing."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARKS["rent_to_revenue_ratio"].benchmark_value:
            suggestions.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['rent_to_revenue_ratio'].benchmark_value:.0%}); seek a lower rent or a smaller footprint."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARKS["labor_to_revenue_ratio"].benchmark_value:
            suggestions.append(
                f"Labor cost takes {labor_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['labor_to_revenue_ratio'].benchmark_value:.0%}); optimise scheduling."
            )
    if project.commission_rate + project.platform_fee_rate > 0.2:
        suggestions.append(
            "Platform commission and fees are high; consider reducing the subsidy-funded "
            "promotions or negotiating delivery terms."
        )
    if ranking:
        suggestions.append(
            f"The net profit is most sensitive to '{ranking[0][0]}'; prioritise control of this driver."
        )
    if not suggestions:
        suggestions.append("All key indicators are within benchmarks; proceed with the plan and monitor monthly.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """One-at-a-time sensitivity analysis of monthly net profit (+/-10% per factor).

    Returns:
        "sensitivity_analysis": list of (factor name, impact) pairs sorted by
            impact, where impact is the mean absolute change of monthly net
            profit (CNY) caused by a 10% change of the factor.
        "suggestions": list of improvement suggestions.
    """
    base_profit = float(analysis_results["net_profit"])
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = float(getattr(project, factor))
        up_profit = _net_profit_for(replace(project, **{factor: value * (1 + SENSITIVITY_CHANGE)}))
        down_profit = _net_profit_for(replace(project, **{factor: value * (1 - SENSITIVITY_CHANGE)}))
        impact = (abs(up_profit - base_profit) + abs(down_profit - base_profit)) / 2.0
        ranking.append((factor, round(impact, 4)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    return {
        "suggestions": _build_suggestions(project, analysis_results, ranking),
        "sensitivity_analysis": ranking,
    }
