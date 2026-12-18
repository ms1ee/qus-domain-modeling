"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Dict, List, Tuple

from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
INF = float("inf")
PERTURBATION = 0.10


@dataclass(frozen=True)
class TieredCostRule:
    """Volume-triggered cost discount (threshold in daily orders)."""

    threshold: float
    discount_rate: float
    rule_type: str  # "ingredient_bulk" or "delivery_subsidy"
    description: str


TIERED_COST_RULES: List[TieredCostRule] = [
    TieredCostRule(200, 0.05, "ingredient_bulk", "Bulk ingredient purchasing: 5% off ingredient cost"),
    TieredCostRule(300, 0.10, "delivery_subsidy", "Delivery subsidy threshold: 10% off platform fee"),
]

SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("Average item price", "avg_item_price"),
    ("Daily customer traffic", "daily_customers"),
    ("Order conversion rate", "conversion_rate"),
    ("Platform subsidy rate", "subsidy_rate"),
    ("Price elasticity coefficient", "price_elasticity"),
    ("Category influence factor", "category_influence"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
]


def _effective_rates(project: object, daily_orders: float) -> Tuple[float, float, List[str]]:
    ingredient = float(project.ingredient_cost_ratio)  # type: ignore[attr-defined]
    platform = float(project.platform_fee_rate)  # type: ignore[attr-defined]
    applied: List[str] = []
    for rule in TIERED_COST_RULES:
        if daily_orders >= rule.threshold:
            if rule.rule_type == "ingredient_bulk":
                ingredient *= 1.0 - rule.discount_rate
            elif rule.rule_type == "delivery_subsidy":
                platform *= 1.0 - rule.discount_rate
            applied.append(rule.description)
    return ingredient, platform, applied


def analyze_costs_and_profits(project: object, prediction_results: Dict[str, object]) -> Dict[str, object]:
    """Compute monthly economics from the forecast and the project cost inputs."""
    daily = float(prediction_results["average_daily_orders"])  # type: ignore[index]
    price = float(prediction_results["customer_unit_price"])  # type: ignore[index]

    ingredient_ratio, platform_rate, applied_rules = _effective_rates(project, daily)
    packaging_ratio = float(project.packaging_cost_ratio)  # type: ignore[attr-defined]
    commission_rate = float(project.commission_rate)  # type: ignore[attr-defined]
    variable_rate = ingredient_ratio + packaging_ratio + commission_rate + platform_rate
    contribution_rate = 1.0 - variable_rate

    monthly_orders = daily * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * packaging_ratio
    commission_cost = monthly_revenue * commission_rate
    platform_cost = monthly_revenue * platform_rate
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_cost

    rent = float(project.monthly_rent)  # type: ignore[attr-defined]
    labor = float(project.monthly_labor_cost)  # type: ignore[attr-defined]
    marketing = float(project.monthly_marketing_cost)  # type: ignore[attr-defined]
    investment = float(project.initial_investment)  # type: ignore[attr-defined]
    depreciation = investment / DEPRECIATION_MONTHS
    fixed_costs = rent + labor + marketing + depreciation

    contribution = monthly_revenue - variable_costs
    net_profit = contribution - fixed_costs
    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    if net_profit > 0:
        payback = investment / net_profit if investment > 0 else 0.0
    else:
        payback = INF

    contribution_per_order = price * contribution_rate
    if contribution_per_order > 0:
        break_even_daily = fixed_costs / (contribution_per_order * DAYS_PER_MONTH)
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * price
    else:
        break_even_daily = INF
        break_even_revenue = INF

    rent_ratio = rent / monthly_revenue if monthly_revenue > 0 else 0.0
    labor_ratio = labor / monthly_revenue if monthly_revenue > 0 else 0.0

    category_contributions = {
        name: price * float(share) * contribution_rate
        for name, share in project.categories.items()  # type: ignore[attr-defined]
    }

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "customer_unit_price": price,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": variable_costs,
        "monthly_fixed_cost": fixed_costs,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "variable_cost_rate": variable_rate,
        "contribution_margin_rate": contribution_rate,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue": break_even_revenue,
        "rent_cost_ratio": rent_ratio,
        "labor_cost_ratio": labor_ratio,
        "cost_breakdown": {
            "ingredient": ingredient_cost,
            "packaging": packaging_cost,
            "commission": commission_cost,
            "platform_fee": platform_cost,
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
            "depreciation": depreciation,
        },
        "applied_tier_rules": applied_rules,
        "category_contributions": category_contributions,
    }


def _evaluate(project: object) -> Dict[str, object]:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _build_suggestions(project: object, analysis: Dict[str, object],
                       impacts: List[Tuple[str, float]]) -> List[str]:
    tips: List[str] = []
    gross_margin = float(analysis["gross_profit_margin"])  # type: ignore[index]
    gm_bench = BENCHMARKS["gross_profit_margin"].industry_value
    if gross_margin < gm_bench:
        tips.append(
            f"Gross profit margin is {_pct(gross_margin)} versus a {_pct(gm_bench)} benchmark: "
            "renegotiate ingredient purchasing and review prices of high-cost items."
        )
    ingredient = float(project.ingredient_cost_ratio)  # type: ignore[attr-defined]
    if ingredient > BENCHMARKS["ingredient_cost_ratio"].industry_value:
        tips.append(
            f"Ingredient cost ratio is {_pct(ingredient)}: standardize portion sizes and "
            "use bulk purchasing tiers to bring it down."
        )
    rent_ratio = float(analysis["rent_cost_ratio"])  # type: ignore[index]
    if rent_ratio > BENCHMARKS["rent_cost_ratio"].industry_value:
        tips.append(
            f"Rent takes {_pct(rent_ratio)} of revenue: renegotiate the lease or favour "
            "higher-traffic locations."
        )
    labor_ratio = float(analysis["labor_cost_ratio"])  # type: ignore[index]
    if labor_ratio > BENCHMARKS["labor_cost_ratio"].industry_value:
        tips.append(
            f"Labor cost is {_pct(labor_ratio)} of revenue: align shift scheduling with the "
            "weekday/weekend demand curve."
        )
    channel_cost = float(project.commission_rate) + float(project.platform_fee_rate)  # type: ignore[attr-defined]
    if channel_cost > BENCHMARKS["commission_rate"].industry_value + BENCHMARKS["platform_fee_rate"].industry_value:
        tips.append(
            f"Platform commission and fees total {_pct(channel_cost)}: grow private-domain "
            "ordering to reduce channel dependence."
        )
    payback = float(analysis["payback_period_months"])  # type: ignore[index]
    if payback == INF:
        tips.append(
            "The store does not pay back under current assumptions: revisit the investment "
            "level or raise traffic and conversion."
        )
    elif payback > BENCHMARKS["payback_period_months"].industry_value:
        tips.append(
            f"Payback period is {payback:.1f} months: review the initial investment or "
            "expand traffic to accelerate recovery."
        )
    subsidy = float(project.subsidy_rate)  # type: ignore[attr-defined]
    if subsidy > 0.10:
        tips.append(
            f"Platform subsidy of {_pct(subsidy)} is high: reduce reliance on subsidised "
            "pricing and build full-price loyalty."
        )
    if impacts:
        top_name = impacts[0][0]
        tips.append(
            f"The most sensitive driver is '{top_name}': monitor it closely in weekly reviews."
        )
    be = float(analysis["break_even_daily_orders"])  # type: ignore[index]
    if be != INF:
        tips.append(f"Keep daily orders above the break-even level of {be:.0f} orders/day.")

    fillers = [
        "Review the weekly demand curve and schedule promotions for low-volume weekdays.",
        "Track the category mix monthly and push high-contribution categories.",
        "Audit fixed costs each quarter against actual monthly revenue.",
    ]
    for filler in fillers:
        if len(tips) >= 3:
            break
        tips.append(filler)
    return tips[:5]


def perform_sensitivity_analysis(project: object, analysis_results: Dict[str, object]) -> Dict[str, object]:
    """Perturb each driver by +10% and rank them by absolute change in monthly net profit.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(name, impact), ...]}``.
    """
    base = _evaluate(project)
    base_net = float(base["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for label, field_name in SENSITIVITY_FACTORS:
        value = float(getattr(project, field_name))
        perturbed = replace(project, **{field_name: value * (1.0 + PERTURBATION)})  # type: ignore[type-var]
        perturbed_net = float(_evaluate(perturbed)["net_profit"])
        impacts.append((label, abs(perturbed_net - base_net)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    merged = dict(base)
    merged.update({k: v for k, v in analysis_results.items() if k not in ("suggestions", "sensitivity_analysis")})
    suggestions = _build_suggestions(project, merged, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
