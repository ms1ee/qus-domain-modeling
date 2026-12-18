"""Cost structure, contribution margin, profit, break-even, sensitivity and suggestions."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
INGREDIENT_BULK_TIERS = ((0, 1.00), (300, 0.97), (500, 0.94), (800, 0.90))
DELIVERY_SUBSIDY_THRESHOLD = 400
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.10
SENSITIVITY_STEP = 0.10
PAYBACK_BENCHMARK_MONTHS = 24.0
SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
)


def ingredient_tier_multiplier(daily_orders: float) -> float:
    """Ingredient cost multiplier from bulk-purchasing tiers."""
    multiplier = 1.0
    for threshold, value in INGREDIENT_BULK_TIERS:
        if daily_orders >= threshold:
            multiplier = value
    return multiplier


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly economics for the predicted order volume.

    Values are monthly (30 operating days) unless noted. payback_period_months is
    float('inf') when the store never pays back (net profit <= 0).
    """
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    price = max(price, 0.01)

    tier_mult = ingredient_tier_multiplier(orders)
    ingredient_ratio = project.ingredient_cost_ratio * tier_mult
    delivery_applied = orders >= DELIVERY_SUBSIDY_THRESHOLD
    platform_rate = project.platform_fee_rate * (
        1.0 - DELIVERY_SUBSIDY_FEE_REDUCTION if delivery_applied else 1.0
    )

    ingredient_per_order = price * ingredient_ratio
    packaging_per_order = price * project.packaging_cost_ratio
    commission_per_order = price * project.commission_rate
    platform_per_order = price * platform_rate
    cogs_per_order = ingredient_per_order + packaging_per_order
    variable_per_order = cogs_per_order + commission_per_order + platform_per_order
    contribution_per_order = price - variable_per_order
    contribution_margin = contribution_per_order / price

    daily_revenue = orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    monthly_gross_profit = monthly_revenue - cogs_per_order * orders * DAYS_PER_MONTH
    gross_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    monthly_variable_cost = variable_per_order * orders * DAYS_PER_MONTH

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed_cost = (
        project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost + depreciation
    )
    net_profit = monthly_revenue - monthly_variable_cost - monthly_fixed_cost

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    if contribution_per_order > 0:
        break_even_orders = monthly_fixed_cost / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_orders = math.inf
    finite_be = math.isfinite(break_even_orders)
    break_even_revenue = break_even_orders * price * DAYS_PER_MONTH if finite_be else math.inf
    margin_of_safety = (orders - break_even_orders) / orders if (finite_be and orders > 0) else 0.0

    rent_ratio = project.monthly_rent / monthly_revenue if monthly_revenue > 0 else 0.0
    labor_ratio = project.monthly_labor_cost / monthly_revenue if monthly_revenue > 0 else 0.0
    marketing_ratio = project.monthly_marketing_cost / monthly_revenue if monthly_revenue > 0 else 0.0

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_days": DAYS_PER_MONTH,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_fixed_cost": monthly_fixed_cost,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "depreciation_monthly": depreciation,
        "per_order_costs": {
            "ingredients": ingredient_per_order,
            "packaging": packaging_per_order,
            "commission": commission_per_order,
            "platform_fee": platform_per_order,
        },
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin": contribution_margin,
        "break_even_daily_orders": break_even_orders,
        "break_even_monthly_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "ingredient_tier_multiplier": tier_mult,
        "delivery_subsidy_applied": delivery_applied,
        "rent_to_revenue_ratio": rent_ratio,
        "labor_to_revenue_ratio": labor_ratio,
        "marketing_to_revenue_ratio": marketing_ratio,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Measure the % change in net profit for a +10% change in each key parameter.

    sensitivity_analysis: (factor, impact %) pairs in parameter entry order.
    sensitivity_ranking: the same pairs sorted by degree of impact (largest first).
    suggestions: 3-5 data-driven improvement suggestions.
    """
    base = float(analysis_results["net_profit"])
    denominator = max(abs(base), 1.0)

    pairs: List[Tuple[str, float]] = []
    for name in SENSITIVITY_FACTORS:
        value = float(getattr(project, name))
        if value == 0.0:
            pairs.append((name, 0.0))
            continue
        perturbed = replace(project, **{name: value * (1.0 + SENSITIVITY_STEP)})
        changed = _net_profit_for(perturbed)
        pairs.append((name, (changed - base) / denominator * 100.0))

    ranking = sorted(pairs, key=lambda pair: abs(pair[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": pairs,
        "sensitivity_ranking": ranking,
    }


def _build_suggestions(
    project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]
) -> List[str]:
    candidates: List[str] = []
    orders = float(results["predicted_daily_orders"])
    gross_margin = float(results["gross_profit_margin"])
    payback = float(results["payback_period_months"])
    break_even = float(results["break_even_daily_orders"])

    if results["net_profit"] <= 0:
        candidates.append(
            "Monthly net profit is not positive; raise daily orders above break-even or cut fixed costs first."
        )
    if gross_margin < 0.60:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1%}, below the 60% benchmark; negotiate bulk "
            "ingredient pricing and tighten portion control to lower the ingredient cost ratio."
        )
    if results["labor_to_revenue_ratio"] > 0.25:
        candidates.append(
            f"Labor cost is {results['labor_to_revenue_ratio']:.1%} of revenue (benchmark 25%); "
            "align shift scheduling with the weekday/weekend demand curve."
        )
    if results["rent_to_revenue_ratio"] > 0.10:
        candidates.append(
            f"Rent is {results['rent_to_revenue_ratio']:.1%} of revenue (benchmark 10%); "
            "renegotiate the lease or prioritise locations with higher exposure."
        )
    if results["marketing_to_revenue_ratio"] > 0.05:
        candidates.append(
            f"Marketing spend is {results['marketing_to_revenue_ratio']:.1%} of revenue; "
            "shift promotions toward high-conversion channels and low-demand days."
        )
    if orders < DELIVERY_SUBSIDY_THRESHOLD:
        candidates.append(
            f"Predicted daily orders ({orders:.0f}) are below the {DELIVERY_SUBSIDY_THRESHOLD}-order "
            "delivery subsidy threshold; grow platform traffic to unlock the delivery fee reduction."
        )
    if math.isfinite(break_even) and orders < break_even * 1.2:
        candidates.append(
            f"Margin of safety is below 20% (break-even {break_even:.0f} orders/day); "
            "invest in traffic and in-store conversion to build a buffer."
        )
    if not math.isfinite(payback) or payback > PAYBACK_BENCHMARK_MONTHS:
        candidates.append(
            "Payback period exceeds 24 months; review the initial investment or raise average item price."
        )
    if ranking and abs(ranking[0][1]) > 0:
        top_name, top_impact = ranking[0]
        candidates.append(
            f"Net profit is most sensitive to {top_name} ({top_impact:+.1f}% for a 10% change); "
            "monitor and manage this driver closely."
        )

    fallbacks = [
        "Adjust the category structure to increase in-store conversion and lift order volume.",
        "Schedule promotions on low-demand weekdays using the weekday and weekend fluctuation curves.",
        "Review the platform subsidy rate against price elasticity to balance demand lift and unit price.",
        "Track commission and platform fee rates monthly and negotiate better platform terms.",
        "Monitor daily order volume against break-even each month and adjust staffing accordingly.",
    ]
    suggestions: List[str] = []
    for text in candidates + fallbacks:
        if text not in suggestions:
            suggestions.append(text)
        if len(suggestions) >= 5:
            break
    return suggestions[:5] if len(suggestions) >= 3 else suggestions + fallbacks[: 3 - len(suggestions)]
