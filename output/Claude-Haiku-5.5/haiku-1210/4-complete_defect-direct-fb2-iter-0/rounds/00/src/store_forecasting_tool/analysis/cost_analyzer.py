"""Cost structure, profitability, break-even and sensitivity analysis.

Monthly economics (30-day month):
    revenue          = daily orders * 30 * customer unit price
    variable costs   = ingredient (tiered discount) + packaging + commission + platform fee
    delivery subsidy = revenue * tier rate (income, tiered by monthly orders)
    fixed costs      = rent + labour + marketing + equipment depreciation
    net profit       = revenue - (variable - subsidy + fixed)
"""
from __future__ import annotations

import dataclasses
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import benchmark_notes
from .prediction_engine import DEFAULT_SUBSIDY_RATE, model_params_from_results, predict_daily_orders

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.6
DEPRECIATION_MONTHS = 36
# Tiered structures: (threshold, multiplier/rate). Highest threshold reached applies.
INGREDIENT_DISCOUNT_TIERS = ((0.0, 1.00), (60000.0, 0.95), (120000.0, 0.90))  # monthly revenue
DELIVERY_SUBSIDY_TIERS = ((0.0, 0.00), (3000.0, 0.01), (6000.0, 0.02))         # monthly orders

VARIABLE_COST_ITEMS = ("ingredient", "packaging", "commission", "platform_fee")
FIXED_COST_ITEMS = ("rent", "labor", "marketing", "depreciation")

PAYBACK_TARGET_MONTHS = 24.0
GROSS_MARGIN_TARGET = 0.55
RENT_RATIO_LIMIT = 0.15
LABOR_RATIO_LIMIT = 0.25

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)
SENSITIVITY_STEP = 0.10

PRICE_SCENARIOS = (("-10% price", 0.90), ("base price", 1.00), ("+10% price", 1.10))


def _tier_value(value: float, tiers: Sequence[Tuple[float, float]]) -> float:
    result = tiers[0][1]
    for threshold, multiplier in tiers:
        if value >= threshold:
            result = multiplier
    return result


def _monthly_economics(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Compute monthly revenue, cost breakdown and profit for given volume and price."""
    monthly_orders = float(daily_orders) * DAYS_PER_MONTH
    revenue = monthly_orders * float(unit_price)

    ingredient_mult = _tier_value(revenue, INGREDIENT_DISCOUNT_TIERS)
    subsidy_rate_tier = _tier_value(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient = revenue * float(project.ingredient_cost_ratio) * ingredient_mult
    packaging = revenue * float(project.packaging_cost_ratio)
    commission = revenue * float(project.commission_rate)
    platform_fee = revenue * float(project.platform_fee_rate)
    subsidy_income = revenue * subsidy_rate_tier

    cogs = ingredient + packaging
    variable_cost = cogs + commission + platform_fee

    depreciation = float(project.initial_investment) * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_cost = rent + labor + marketing + depreciation

    contribution = revenue - variable_cost + subsidy_income
    total_cost = variable_cost + fixed_cost - subsidy_income
    net_profit = revenue - total_cost

    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "cogs": cogs,
        "variable_cost": variable_cost,
        "subsidy_income": subsidy_income,
        "contribution": contribution,
        "depreciation": depreciation,
        "fixed_cost": fixed_cost,
        "total_cost": total_cost,
        "net_profit": net_profit,
        "ingredient_multiplier": ingredient_mult,
        "delivery_subsidy_rate": subsidy_rate_tier,
        "cost_breakdown": {
            "ingredient": ingredient,
            "packaging": packaging,
            "commission": commission,
            "platform_fee": platform_fee,
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
            "depreciation": depreciation,
        },
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure and profit KPIs from a prediction result.

    The returned dict always contains finite-or-inf numeric values (never None):
    "predicted_daily_orders", "avg_item_price" (customer unit price after subsidy),
    "gross_profit_margin", "net_profit" (monthly, CNY), "payback_period_months"
    (float('inf') when the investment is never recovered).
    """
    daily = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get("subsidized_unit_price", project.avg_item_price))
    eco = _monthly_economics(project, daily, unit_price)

    revenue = eco["revenue"]
    gross_margin = (revenue - eco["cogs"]) / revenue if revenue > 0 else 0.0

    investment = float(project.initial_investment)
    monthly_cash_flow = eco["net_profit"] + eco["depreciation"]
    if investment <= 0:
        payback = 0.0
    elif monthly_cash_flow <= 0:
        payback = float("inf")
    else:
        payback = investment / monthly_cash_flow

    contribution_ratio = eco["contribution"] / revenue if revenue > 0 else 0.0
    contribution_per_order = unit_price * contribution_ratio
    if contribution_per_order > 0:
        break_even = eco["fixed_cost"] / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even = float("inf")

    result: Dict[str, Any] = {
        "predicted_daily_orders": daily,
        "avg_item_price": unit_price,
        "gross_profit_margin": gross_margin,
        "net_profit": eco["net_profit"],
        "payback_period_months": payback,
        "menu_item_price": float(project.avg_item_price),
        "initial_investment": investment,
        "monthly_revenue": revenue,
        "monthly_variable_cost": eco["variable_cost"],
        "monthly_fixed_cost": eco["fixed_cost"],
        "monthly_contribution": eco["contribution"],
        "monthly_subsidy_income": eco["subsidy_income"],
        "monthly_depreciation": eco["depreciation"],
        "monthly_cash_flow": monthly_cash_flow,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even,
        "ingredient_tier_multiplier": eco["ingredient_multiplier"],
        "delivery_subsidy_rate": eco["delivery_subsidy_rate"],
        "cost_breakdown": eco["cost_breakdown"],
        "cost_classification": {
            "variable": list(VARIABLE_COST_ITEMS),
            "fixed": list(FIXED_COST_ITEMS),
        },
        "subsidy_rate": float(prediction_results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE)),
        "price_elasticity": float(prediction_results.get("price_elasticity", 1.5)),
        "category_influence_factor": float(prediction_results.get("category_influence_factor", 1.0)),
    }
    for key in ("exposure", "in_store_conversion_rate", "order_conversion_rate", "category_match"):
        if key in prediction_results:
            result[key] = float(prediction_results[key])
    if "daily_orders_fluctuation" in prediction_results:
        result["daily_orders_fluctuation"] = prediction_results["daily_orders_fluctuation"]
    return result


def _build_suggestions(project: Project, results: Dict[str, Any],
                       ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net = results["net_profit"]
    revenue = results["monthly_revenue"]

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f} CNY). Reduce fixed costs or raise "
            "daily orders / unit price before committing the investment."
        )
    else:
        suggestions.append(
            f"Monthly net profit is positive ({net:,.0f} CNY); keep volume at or above the "
            "predicted level to stay profitable."
        )

    payback = results["payback_period_months"]
    if math.isinf(payback):
        suggestions.append(
            "The initial investment is never recovered at the current volume; re-evaluate the "
            "site or reduce the investment."
        )
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month "
            "target; consider a lower investment or higher throughput."
        )

    be = results["break_even_daily_orders"]
    pred = results["predicted_daily_orders"]
    if math.isinf(be):
        suggestions.append(
            "Contribution per order is not positive; unit economics (pricing or variable cost "
            "ratios) must be fixed first."
        )
    elif pred < be:
        gap = (be - pred) / be * 100.0
        suggestions.append(
            f"Predicted orders ({pred:.1f}/day) are {gap:.1f}% below break-even ({be:.1f}/day). "
            "Increase traffic or conversion, or reduce fixed costs."
        )
    else:
        margin = (pred - be) / pred * 100.0 if pred > 0 else 0.0
        suggestions.append(
            f"Predicted orders exceed break-even ({be:.1f}/day) by {margin:.1f}%."
        )

    if results["gross_profit_margin"] < GROSS_MARGIN_TARGET:
        suggestions.append(
            f"Gross profit margin is {results['gross_profit_margin']:.1%}, below the "
            f"{GROSS_MARGIN_TARGET:.0%} target; review ingredient purchasing and portion control."
        )

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        if rent_ratio > RENT_RATIO_LIMIT:
            suggestions.append(
                f"Rent accounts for {rent_ratio:.1%} of revenue (limit {RENT_RATIO_LIMIT:.0%}); "
                "negotiate rent or seek a higher-traffic location."
            )
        if labor_ratio > LABOR_RATIO_LIMIT:
            suggestions.append(
                f"Labour accounts for {labor_ratio:.1%} of revenue (limit {LABOR_RATIO_LIMIT:.0%}); "
                "optimise staffing schedules."
            )

    for note in benchmark_notes(project):
        suggestions.append(f"Benchmark: {note}")

    if ranking:
        name, delta = ranking[0]
        if delta >= 0:
            suggestions.append(
                f"Most sensitive factor: {name} (+{delta:,.0f} CNY/month when raised by "
                f"{SENSITIVITY_STEP:.0%}). Prioritise managing this factor."
            )
        else:
            suggestions.append(
                f"Most sensitive factor: {name} ({delta:,.0f} CNY/month when raised by "
                f"{SENSITIVITY_STEP:.0%}). Keep it under tight control."
            )

    if not suggestions:
        suggestions.append("Operating indicators are within benchmark ranges.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by their effect on monthly net profit and build suggestions.

    Each factor is raised by 10% and the change in monthly net profit (CNY) is recorded.
    Returns {"suggestions": [...], "sensitivity_analysis": [(factor, delta), ...]} with
    the pairs sorted by absolute impact (largest first).
    """
    params = model_params_from_results(analysis_results)
    base_net = float(analysis_results["net_profit"])

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = float(getattr(project, factor))
        variant = dataclasses.replace(project, **{factor: value * (1.0 + SENSITIVITY_STEP)})
        prediction = predict_daily_orders(variant, **params)
        variant_result = analyze_costs_and_profits(variant, prediction)
        impacts.append((factor, float(variant_result["net_profit"] - base_net)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": [(name, float(delta)) for name, delta in impacts],
    }


def _interpolate_crossing(xs: List[float], revenue: List[float],
                          cost: List[float]) -> Optional[Tuple[float, float]]:
    """Return the (orders, monthly amount) where revenue first reaches cost, or None."""
    for i in range(1, len(xs)):
        d_prev = revenue[i - 1] - cost[i - 1]
        d_cur = revenue[i] - cost[i]
        if d_prev < 0 <= d_cur:
            t = -d_prev / (d_cur - d_prev)
            x = xs[i - 1] + t * (xs[i] - xs[i - 1])
            y = revenue[i - 1] + t * (revenue[i] - revenue[i - 1])
            return x, y
    return None


def build_break_even_curve(project: Project, analysis_results: Dict[str, Any],
                           points: int = 60) -> Dict[str, Any]:
    """Build revenue and total-cost curves against daily orders for several price scenarios.

    Returns {"daily_orders", "scenarios": {label: {"revenue", "cost"}},
             "break_even_points": {label: (orders, amount) or None},
             "predicted_daily_orders", "break_even_daily_orders"}.
    """
    subsidy = float(analysis_results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
    base_price = float(project.avg_item_price) * (1.0 - subsidy)
    predicted = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])

    upper = max(predicted * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    step = upper / (points - 1)
    orders = [step * i for i in range(points)]

    scenarios: Dict[str, Dict[str, List[float]]] = {}
    break_even_points: Dict[str, Optional[Tuple[float, float]]] = {}
    for label, multiplier in PRICE_SCENARIOS:
        price = base_price * multiplier
        revenue: List[float] = []
        cost: List[float] = []
        for x in orders:
            eco = _monthly_economics(project, x, price)
            revenue.append(eco["revenue"])
            cost.append(eco["total_cost"])
        scenarios[label] = {"revenue": revenue, "cost": cost}
        break_even_points[label] = _interpolate_crossing(orders, revenue, cost)

    return {
        "daily_orders": orders,
        "scenarios": scenarios,
        "break_even_points": break_even_points,
        "predicted_daily_orders": predicted,
        "break_even_daily_orders": break_even,
    }
