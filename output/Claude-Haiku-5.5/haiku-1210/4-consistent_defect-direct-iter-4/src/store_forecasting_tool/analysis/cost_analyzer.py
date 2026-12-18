"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace

from ..core.project_models import DAYS_PER_MONTH, DEPRECIATION_MONTHS, Project
from .prediction_engine import predict_daily_orders

# (monthly order threshold, ingredient discount): bulk purchasing tiers
INGREDIENT_BULK_TIERS = ((0, 0.00), (6000, 0.03), (12000, 0.06))
# (monthly revenue threshold, platform fee rate reduction): delivery/platform rebate tiers
PLATFORM_FEE_TIERS = ((0, 0.00), (200000, 0.01), (400000, 0.02))

SENSITIVITY_SHIFT = 0.10
SENSITIVITY_FACTORS = [
    "daily_customers",
    "avg_item_price",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
]


def _tier_value(tiers: tuple, value: float) -> float:
    result = tiers[0][1]
    for threshold, tier_value in tiers:
        if value >= threshold:
            result = tier_value
    return result


def monthly_financials(project: Project, daily_orders: float) -> dict:
    """Compute monthly revenue, costs and profit for a given daily order volume."""
    daily_orders = max(0.0, float(daily_orders))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    unit_price = project.customer_unit_price()
    revenue = monthly_orders * unit_price

    ingredient_discount = _tier_value(INGREDIENT_BULK_TIERS, monthly_orders)
    fee_reduction = _tier_value(PLATFORM_FEE_TIERS, revenue)
    effective_fee_rate = max(0.0, float(project.platform_fee_rate) - fee_reduction)

    ingredient_cost = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_cost = revenue * project.packaging_cost_ratio
    commission_cost = revenue * project.commission_rate
    platform_fee = revenue * effective_fee_rate
    cogs = ingredient_cost + packaging_cost
    variable_costs = cogs + commission_cost + platform_fee

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )
    gross_profit = revenue - cogs
    net_profit = revenue - variable_costs - fixed_costs
    contribution_per_order = (revenue - variable_costs) / monthly_orders if monthly_orders > 0 else 0.0

    return {
        "daily_orders": daily_orders,
        "monthly_orders": monthly_orders,
        "unit_price": unit_price,
        "monthly_revenue": revenue,
        "ingredient_discount": ingredient_discount,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_rate_effective": effective_fee_rate,
        "platform_fee": platform_fee,
        "variable_costs": variable_costs,
        "depreciation": depreciation,
        "fixed_costs": fixed_costs,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_profit / revenue if revenue > 0 else 0.0,
        "monthly_net_profit": net_profit,
        "monthly_cash_flow": net_profit + depreciation,
        "contribution_per_order": contribution_per_order,
    }


def break_even_daily_orders(project: Project) -> float:
    """Smallest daily order volume with non-negative monthly net profit."""

    def net_at(orders: float) -> float:
        return monthly_financials(project, orders)["monthly_net_profit"]

    if net_at(0.0) >= 0:
        return 0.0
    high = 1.0
    while net_at(high) < 0:
        high *= 2.0
        if high > 1e7:
            return float("inf")
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if net_at(mid) < 0:
            low = mid
        else:
            high = mid
    return high


def scenario_profit_curve(project: Project, max_daily_orders: float, points: int = 60) -> list[tuple[float, float]]:
    """Monthly net profit for a range of daily order volumes."""
    max_daily_orders = max(1.0, float(max_daily_orders))
    step = max_daily_orders / points
    return [
        (i * step, monthly_financials(project, i * step)["monthly_net_profit"])
        for i in range(points + 1)
    ]


def contribution_margin_analysis(project: Project) -> dict:
    """Unit contribution per product line (category) and blended.

    Assumes all categories share the average customer unit price and the
    project-level cost ratios; each category's share weights its contribution.
    """
    orders = predict_daily_orders(project)["predicted_daily_orders"]
    fin = monthly_financials(project, orders)
    unit_price = project.customer_unit_price()
    variable_ratio = (
        project.ingredient_cost_ratio * (1.0 - fin["ingredient_discount"])
        + project.packaging_cost_ratio
        + project.commission_rate
        + fin["platform_fee_rate_effective"]
    )
    unit_variable_cost = unit_price * variable_ratio
    unit_contribution = unit_price - unit_variable_cost
    cm_ratio = unit_contribution / unit_price if unit_price > 0 else 0.0

    categories = project.categories or {"all products": 1.0}
    total_share = sum(categories.values()) or 1.0
    rows = []
    for name, share in categories.items():
        weight = share / total_share
        rows.append(
            {
                "category": name,
                "share": weight,
                "unit_price": unit_price,
                "unit_variable_cost": unit_variable_cost,
                "unit_contribution": unit_contribution,
                "contribution_margin_ratio": cm_ratio,
                "weighted_contribution": weight * unit_contribution,
            }
        )
    return {
        "categories": rows,
        "blended_unit_contribution": unit_contribution,
        "contribution_margin_ratio": cm_ratio,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute profitability KPIs from the forecast and cost parameters."""
    orders = float(prediction_results["predicted_daily_orders"])
    fin = monthly_financials(project, orders)

    if project.initial_investment <= 0:
        payback = 0.0
    elif fin["monthly_cash_flow"] > 0:
        payback = project.initial_investment / fin["monthly_cash_flow"]
    else:
        payback = float("inf")

    break_even = break_even_daily_orders(project)
    return {
        "predicted_daily_orders": orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": fin["unit_price"],
        "daily_revenue": fin["monthly_revenue"] / DAYS_PER_MONTH,
        "monthly_revenue": fin["monthly_revenue"],
        "gross_profit_margin": fin["gross_profit_margin"],
        "monthly_gross_profit": fin["gross_profit"],
        "monthly_fixed_costs": fin["fixed_costs"],
        "monthly_variable_costs": fin["variable_costs"],
        "contribution_per_order": fin["contribution_per_order"],
        "break_even_daily_orders": break_even,
        "net_profit": fin["monthly_net_profit"],
        "daily_net_profit": fin["monthly_net_profit"] / DAYS_PER_MONTH,
        "payback_period_months": float(payback),
        "cost_breakdown": {
            "ingredient_cost": fin["ingredient_cost"],
            "packaging_cost": fin["packaging_cost"],
            "commission_cost": fin["commission_cost"],
            "platform_fee": fin["platform_fee"],
            "rent": float(project.monthly_rent),
            "labor": float(project.monthly_labor_cost),
            "marketing": float(project.monthly_marketing_cost),
            "depreciation": fin["depreciation"],
        },
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit of a +10% change, and suggest actions."""
    base_orders = float(analysis_results["predicted_daily_orders"])
    base_net = monthly_financials(project, base_orders)["monthly_net_profit"]

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        current = getattr(project, factor)
        if not isinstance(current, (int, float)):
            continue
        shifted = replace(project, **{factor: float(current) * (1.0 + SENSITIVITY_SHIFT)})
        shifted_orders = predict_daily_orders(shifted)["predicted_daily_orders"]
        shifted_net = monthly_financials(shifted, shifted_orders)["monthly_net_profit"]
        impacts.append((factor, round(abs(shifted_net - base_net), 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {
        "sensitivity_analysis": impacts,
        "suggestions": suggestions,
    }


def _build_suggestions(project: Project, results: dict, impacts: list[tuple[str, float]]) -> list[str]:
    candidates: list[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    net = float(results.get("net_profit", 0.0))
    break_even = float(results.get("break_even_daily_orders", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))
    payback = float(results.get("payback_period_months", 0.0))

    if net < 0 and math.isfinite(break_even):
        candidates.append(
            f"The store is loss-making at {orders:.0f} orders/day; raise daily orders to at "
            f"least {break_even:.0f} or reduce fixed costs to reach break-even."
        )
    if project.ingredient_cost_ratio > 0.32:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio * 100:.1f}%; renegotiate "
            "supplier prices, use bulk purchasing and tighten portion control."
        )
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.22:
            candidates.append(
                f"Labor cost is {labor_ratio * 100:.1f}% of revenue; optimize shift scheduling "
                "to match the weekday/weekend demand curve."
            )
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.10:
            candidates.append(
                f"Rent is {rent_ratio * 100:.1f}% of revenue; review lease terms or sales-linked rent."
            )
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > 0.06:
            candidates.append(
                f"Marketing spend is {marketing_ratio * 100:.1f}% of revenue; shift spend to "
                "channels with the best conversion."
            )
    channel_ratio = project.commission_rate + project.platform_fee_rate
    if channel_ratio > 0.22:
        candidates.append(
            f"Platform commission and fees total {channel_ratio * 100:.1f}%; grow direct and "
            "private-domain ordering to reduce channel dependence."
        )
    if project.platform_subsidy_rate > 0.08:
        candidates.append(
            f"Platform subsidy is {project.platform_subsidy_rate * 100:.1f}%; test a lower subsidy "
            "rate, since demand gains may not offset the discount."
        )
    if impacts:
        top_factor = impacts[0][0]
        candidates.append(
            f"'{top_factor}' is the most profit-sensitive driver; assign owners and monitor it weekly."
        )
    if math.isfinite(payback) and payback > 24:
        candidates.append(
            f"Payback period is {payback:.1f} months; consider cutting the initial investment "
            "or phasing the fit-out."
        )

    generic = [
        "Track daily orders against the weekday/weekend/holiday curve to schedule staff and stock.",
        "Review gross profit margin monthly and reprice items that fall below target margin.",
        "Refresh the category mix based on sales data to lift the in-store conversion rate.",
    ]
    for item in generic:
        if len(candidates) >= 3:
            break
        candidates.append(item)
    return candidates[:5]
