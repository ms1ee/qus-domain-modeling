"""Cost structure analysis, contribution margin, break-even and optimization suggestions."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..core.project_models import Project

MONTH_DAYS = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_SHIFT = 0.10

# (monthly revenue threshold, ingredient purchase discount) - bulk purchasing tiers
INGREDIENT_BULK_TIERS: List[Tuple[float, float]] = [(0.0, 0.0), (150000.0, 0.03), (300000.0, 0.06)]
# (monthly order threshold, share of platform fee rebated) - delivery subsidy tiers
DELIVERY_SUBSIDY_TIERS: List[Tuple[float, float]] = [(0.0, 0.0), (6000.0, 0.10), (9000.0, 0.20)]

SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("Daily orders", "daily_orders"),
    ("Customer unit price", "unit_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
]


def _tier_value(tiers: List[Tuple[float, float]], amount: float) -> float:
    value = tiers[0][1]
    for threshold, tier_value in tiers:
        if amount >= threshold:
            value = tier_value
    return value


def calculate_monthly_breakdown(
    project: Project,
    daily_orders: float,
    unit_price: float,
    overrides: Optional[Dict[str, float]] = None,
) -> dict:
    """Monthly P&L breakdown with fixed/variable split and tiered cost structure.

    ``overrides`` may replace any of: ingredient_cost_ratio, packaging_cost_ratio,
    commission_rate, platform_fee_rate, monthly_rent, monthly_labor_cost,
    monthly_marketing_cost.
    """
    o = dict(overrides or {})
    ingredient_ratio = float(o.get("ingredient_cost_ratio", project.ingredient_cost_ratio))
    packaging_ratio = float(o.get("packaging_cost_ratio", project.packaging_cost_ratio))
    commission = float(o.get("commission_rate", project.commission_rate))
    platform_fee = float(o.get("platform_fee_rate", project.platform_fee_rate))
    rent = float(o.get("monthly_rent", project.monthly_rent))
    labor = float(o.get("monthly_labor_cost", project.monthly_labor_cost))
    marketing = float(o.get("monthly_marketing_cost", project.monthly_marketing_cost))
    investment = float(project.initial_investment)
    unit_price = float(unit_price)

    monthly_orders = max(float(daily_orders), 0.0) * MONTH_DAYS
    revenue = monthly_orders * unit_price

    ingredient_discount = _tier_value(INGREDIENT_BULK_TIERS, revenue)
    delivery_rebate = _tier_value(DELIVERY_SUBSIDY_TIERS, monthly_orders)
    effective_fee = platform_fee * (1.0 - delivery_rebate)

    variable_costs = {
        "ingredient": revenue * ingredient_ratio * (1.0 - ingredient_discount),
        "packaging": revenue * packaging_ratio,
        "commission": revenue * commission,
        "platform_fee": revenue * effective_fee,
    }
    variable_total = sum(variable_costs.values())
    gross_profit = revenue - variable_total

    fixed_costs = {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": investment / DEPRECIATION_MONTHS,
    }
    fixed_total = sum(fixed_costs.values())
    net_profit = gross_profit - fixed_total

    if revenue > 0:
        variable_rate = variable_total / revenue
        gross_margin = gross_profit / revenue
    else:
        variable_rate = ingredient_ratio + packaging_ratio + commission + effective_fee
        gross_margin = 0.0
    contribution_per_order = unit_price * (1.0 - variable_rate)
    if contribution_per_order > 0:
        break_even = fixed_total / (MONTH_DAYS * contribution_per_order)
    else:
        break_even = float("inf")

    return {
        "unit_price": unit_price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "variable_rate": variable_rate,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even,
        "ingredient_discount_rate": ingredient_discount,
        "delivery_rebate_rate": delivery_rebate,
        "effective_platform_fee_rate": effective_fee,
    }


def _payback_months(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return float("inf")  # never pays back
    return initial_investment / net_profit


def _category_allocation(project: Project, breakdown: dict) -> dict:
    total_ratio = sum(max(float(v), 0.0) for v in project.categories.values())
    result = {}
    for name, ratio in project.categories.items():
        share = (max(float(ratio), 0.0) / total_ratio) if total_ratio > 0 else 0.0
        result[name] = {
            "share": share,
            "unit_contribution": breakdown["contribution_per_order"],
            "monthly_contribution": share * breakdown["monthly_gross_profit"],
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Cost structure, contribution, profit and payback analysis."""
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    bd = calculate_monthly_breakdown(project, orders, price)
    payback = _payback_months(float(project.initial_investment), bd["net_profit"])

    total_cost = bd["monthly_variable_costs"] + bd["monthly_fixed_costs"]
    fixed_share = bd["monthly_fixed_costs"] / total_cost if total_cost > 0 else 0.0
    variable_share = bd["monthly_variable_costs"] / total_cost if total_cost > 0 else 0.0

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": bd["gross_profit_margin"],
        "net_profit": bd["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": bd["monthly_revenue"],
        "monthly_gross_profit": bd["monthly_gross_profit"],
        "monthly_variable_costs": bd["monthly_variable_costs"],
        "monthly_fixed_costs": bd["monthly_fixed_costs"],
        "variable_costs": bd["variable_costs"],
        "fixed_costs": bd["fixed_costs"],
        "contribution_per_order": bd["contribution_per_order"],
        "break_even_daily_orders": bd["break_even_daily_orders"],
        "ingredient_discount_rate": bd["ingredient_discount_rate"],
        "delivery_rebate_rate": bd["delivery_rebate_rate"],
        "category_contribution": _category_allocation(project, bd),
        "cost_structure": {"fixed_share": fixed_share, "variable_share": variable_share},
    }


def _sensitivity_base(project: Project, analysis_results: dict) -> Tuple[float, float, dict]:
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    bd = calculate_monthly_breakdown(project, orders, price)
    return orders, price, bd


def _build_suggestions(project: Project, analysis_results: dict, bd: dict) -> List[str]:
    revenue = bd["monthly_revenue"]
    labor_share = float(project.monthly_labor_cost) / revenue if revenue > 0 else 0.0
    rent_share = float(project.monthly_rent) / revenue if revenue > 0 else 0.0
    channel_share = float(project.commission_rate) + bd["effective_platform_fee_rate"]
    net = bd["net_profit"]
    payback = float(analysis_results.get("payback_period_months", float("inf")))
    gross_margin = bd["gross_profit_margin"]
    be = bd["break_even_daily_orders"]
    orders = float(analysis_results["predicted_daily_orders"])
    be_text = f"{be:.0f}" if math.isfinite(be) else "n/a"

    candidates: List[str] = []
    if net <= 0:
        candidates.append(
            f"Monthly net profit is negative; raise daily orders above the break-even level "
            f"of about {be_text} orders/day (current forecast {orders:.0f})."
        )
    if float(project.ingredient_cost_ratio) > 0.35:
        candidates.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the 35% benchmark; "
            "renegotiate supplier contracts, standardize portioning and use bulk-purchase tiers."
        )
    if labor_share > 0.25:
        candidates.append(
            f"Labor cost takes {labor_share:.1%} of revenue (benchmark <= 25%); align staffing with "
            "the peak days shown in the weekly order curve."
        )
    if rent_share > 0.12:
        candidates.append(
            f"Rent accounts for {rent_share:.1%} of revenue (benchmark <= 12%); renegotiate the lease "
            "or review the location's sales density."
        )
    if channel_share > 0.25:
        candidates.append(
            f"Commission and platform fees total {channel_share:.1%} of the price; grow self-ordering "
            "and private-domain channels to reduce channel dependency."
        )
    if float(project.conversion_rate) < 0.25:
        candidates.append(
            f"In-store conversion of {project.conversion_rate:.1%} is below the 25% benchmark; improve "
            "menu merchandising and combo offers in the highest-contribution categories."
        )
    if gross_margin < 0.55:
        candidates.append(
            f"Gross margin of {gross_margin:.1%} is low; review menu pricing and the subsidy rate."
        )
    if math.isfinite(payback) and payback > 24:
        candidates.append(
            f"Payback period of {payback:.0f} months exceeds 24 months; prioritize volume growth and "
            "cost control to shorten the investment recovery cycle."
        )

    fillers = [
        "Schedule promotions on low-traffic weekdays using the weekly order curve.",
        "Test the platform subsidy rate: the volume gain from price elasticity must outweigh the price concession.",
        "Review the category mix and give higher-contribution categories more menu exposure.",
        "Track the sensitivity ranking monthly and focus cost control on the top-ranked factors.",
    ]
    final = (candidates + fillers)[:5]
    if len(final) < 3:
        final = (final + fillers)[:3]
    return final


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and produce suggestions.

    Each factor is increased by 10% while others are held constant. The impact
    is the change in monthly net profit, sorted by absolute magnitude.
    """
    orders, price, base_bd = _sensitivity_base(project, analysis_results)
    base_net = base_bd["net_profit"]
    impacts: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        if key == "daily_orders":
            bd = calculate_monthly_breakdown(project, orders * (1 + SENSITIVITY_SHIFT), price)
        elif key == "unit_price":
            bd = calculate_monthly_breakdown(project, orders, price * (1 + SENSITIVITY_SHIFT))
        else:
            value = float(getattr(project, key)) * (1 + SENSITIVITY_SHIFT)
            bd = calculate_monthly_breakdown(project, orders, price, {key: value})
        impacts.append((label, round(bd["net_profit"] - base_net, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(project, analysis_results, base_bd),
        "sensitivity_analysis": impacts,
    }
