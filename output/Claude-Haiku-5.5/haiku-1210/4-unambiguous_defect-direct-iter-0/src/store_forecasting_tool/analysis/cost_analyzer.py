"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Dict, List, Tuple

from ..core.project_models import DAYS_PER_MONTH, DEPRECIATION_MONTHS, Project
from .prediction_engine import predict_daily_orders

# Tiered cost structure: (threshold, rate). The highest threshold reached applies.
INGREDIENT_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.0),
    (80000.0, 0.02),
    (150000.0, 0.04),
    (300000.0, 0.06),
)  # keyed by monthly revenue -> discount on ingredient cost ratio
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.0),
    (1500.0, 0.10),
    (3000.0, 0.20),
)  # keyed by monthly orders -> reduction of platform fee rate

SENSITIVITY_STEP = 0.10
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
    "initial_investment",
    "platform_subsidy_rate",
    "category_influence_factor",
)
RENT_RATIO_LIMIT = 0.15
PAYBACK_TARGET_MONTHS = 24.0
MIN_SAFETY_MARGIN = 0.20
INGREDIENT_BENCHMARK_HIGH = 0.38
COMMISSION_FEE_LIMIT = 0.25
CONVERSION_BENCHMARK_LOW = 0.10


def _tier_rate(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    rate = 0.0
    for threshold, tier_rate in tiers:
        if value >= threshold:
            rate = tier_rate
    return rate


def analyze_costs_and_profits(project: Project, prediction_results: Dict) -> Dict:
    """Compute unit economics, monthly profit and payback for a project.

    Returned values are always numeric (never None). Sentinel -1.0 is used for
    "payback not reached" and "break-even not achievable".
    """
    orders = max(0.0, float(prediction_results.get("predicted_daily_orders", 0.0)))
    price = max(0.0, float(prediction_results.get("effective_unit_price", project.avg_item_price)))

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_discount = _tier_rate(monthly_revenue, INGREDIENT_DISCOUNT_TIERS)
    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    fee_reduction = _tier_rate(monthly_orders, DELIVERY_SUBSIDY_TIERS)
    platform_rate = float(project.platform_fee_rate) * (1.0 - fee_reduction)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission = float(project.commission_rate)

    variable_ratio = ingredient_ratio + packaging_ratio + commission + platform_rate
    variable_cost_per_order = price * variable_ratio
    contribution_per_order = price - variable_cost_per_order
    contribution_margin_rate = contribution_per_order / price if price > 0 else 0.0
    gross_profit_margin = 1.0 - ingredient_ratio - packaging_ratio

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_costs = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
        + depreciation
    )
    monthly_variable_costs = monthly_orders * variable_cost_per_order
    monthly_total_costs = fixed_costs + monthly_variable_costs
    monthly_net_profit = monthly_revenue - monthly_total_costs
    annual_net_profit = monthly_net_profit * 12.0
    monthly_contribution = monthly_revenue - monthly_variable_costs

    if contribution_per_order > 0:
        break_even_daily_orders = fixed_costs / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_daily_orders = -1.0

    if break_even_daily_orders < 0 or orders <= 0:
        safety_margin = -1.0
    else:
        safety_margin = (orders - break_even_daily_orders) / orders

    investment = float(project.initial_investment)
    if investment <= 0:
        payback_months = 0.0
    elif monthly_net_profit > 0:
        payback_months = investment / monthly_net_profit
    else:
        payback_months = -1.0

    rent_to_revenue = float(project.monthly_rent) / monthly_revenue if monthly_revenue > 0 else 0.0

    category_contribution = {}
    for name, share in project.normalized_categories().items():
        category_contribution[name] = {
            "share": share,
            "unit_contribution": contribution_per_order,
            "monthly_contribution": monthly_contribution * share,
        }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_discount": ingredient_discount,
        "ingredient_cost_ratio": ingredient_ratio,
        "packaging_cost_ratio": packaging_ratio,
        "commission_rate": commission,
        "delivery_fee_reduction": fee_reduction,
        "platform_fee_rate": platform_rate,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_rate": contribution_margin_rate,
        "gross_profit_margin": gross_profit_margin,
        "monthly_fixed_costs": fixed_costs,
        "monthly_depreciation": depreciation,
        "monthly_variable_costs": monthly_variable_costs,
        "monthly_total_costs": monthly_total_costs,
        "monthly_net_profit": monthly_net_profit,
        "net_profit": monthly_net_profit,
        "annual_net_profit": annual_net_profit,
        "break_even_daily_orders": break_even_daily_orders,
        "safety_margin": safety_margin,
        "payback_period_months": payback_months,
        "rent_to_revenue_ratio": rent_to_revenue,
        "category_contribution": category_contribution,
    }


def _net_profit_for(project: Project) -> float:
    predictions = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, predictions)["net_profit"])


def _build_suggestions(project: Project, results: Dict, ranking: List[Tuple[str, float]]) -> List[str]:
    tips: List[str] = []
    ingredient = float(results.get("ingredient_cost_ratio", project.ingredient_cost_ratio))
    commission_fee = float(results.get("commission_rate", project.commission_rate)) + float(
        results.get("platform_fee_rate", project.platform_fee_rate)
    )
    rent_ratio = float(results.get("rent_to_revenue_ratio", 0.0))
    payback = float(results.get("payback_period_months", -1.0))
    margin = float(results.get("safety_margin", -1.0))
    break_even = float(results.get("break_even_daily_orders", -1.0))
    conversion = float(project.conversion_rate)

    if ingredient > INGREDIENT_BENCHMARK_HIGH:
        tips.append(
            f"Ingredient cost ratio is {ingredient:.1%}, above the {INGREDIENT_BENCHMARK_HIGH:.0%} benchmark: "
            "renegotiate supplier contracts, standardise portions and use bulk-purchase tiers."
        )
    if commission_fee > COMMISSION_FEE_LIMIT:
        tips.append(
            f"Commissions and platform fees total {commission_fee:.1%} of price: shift part of the orders "
            "to direct channels, membership and self-pickup."
        )
    if rent_ratio > RENT_RATIO_LIMIT:
        tips.append(
            f"Rent accounts for {rent_ratio:.1%} of revenue (limit {RENT_RATIO_LIMIT:.0%}): "
            "review the lease terms or relocate to a lower-rent location."
        )
    if payback < 0:
        tips.append(
            "The store does not pay back under current assumptions: raise order volume or cut fixed costs."
        )
    elif payback > PAYBACK_TARGET_MONTHS:
        tips.append(
            f"Payback of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target: "
            "review the investment scale and fixed cost base."
        )
    if break_even > 0 and 0 <= margin < MIN_SAFETY_MARGIN:
        tips.append(
            f"Safety margin is only {margin:.1%} above break-even ({break_even:.1f} orders/day): "
            "invest in traffic and in-store conversion."
        )
    if conversion < CONVERSION_BENCHMARK_LOW:
        tips.append(
            f"In-store conversion of {conversion:.1%} is below the {CONVERSION_BENCHMARK_LOW:.0%} benchmark: "
            "improve menu presentation, service speed and promotion."
        )
    for name, change in ranking[:2]:
        if change == 0:
            continue
        tips.append(
            f"Most sensitive drivers: {name} (+{SENSITIVITY_STEP:.0%} changes monthly net profit by "
            f"{change:+,.0f}); control and monitor this factor closely."
        )
    if not tips:
        tips.append("Operating structure is within benchmarks: keep monitoring orders, costs and conversion.")
    return tips[:6]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict) -> Dict:
    """Rank factors by the change in monthly net profit caused by a +10% change.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list[(factor name, net profit change)] sorted by absolute impact}
    """
    if "net_profit" in analysis_results:
        baseline = float(analysis_results["net_profit"])
    else:
        baseline = _net_profit_for(project)

    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        changed = dataclasses.replace(project, **{factor: base_value * (1.0 + SENSITIVITY_STEP)})
        change = _net_profit_for(changed) - baseline
        ranking.append((factor, float(change)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
