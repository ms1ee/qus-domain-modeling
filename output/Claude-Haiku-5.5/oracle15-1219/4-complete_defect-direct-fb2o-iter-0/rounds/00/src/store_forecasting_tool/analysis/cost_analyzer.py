"""Cost structure analysis, profit forecasting and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project
from .config import get_settings

INF = float("inf")

# Tiered cost structure: (monthly revenue threshold, ingredient cost multiplier).
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (300_000.0, 0.90),
    (150_000.0, 0.95),
)
# Delivery subsidy: platform fee reduction once daily orders reach the threshold.
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 300.0
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.01

SENSITIVITY_STEP = 0.10
FIXED_COST_KEYS = {
    "monthly_rent": "rent",
    "monthly_labor_cost": "core_labor",
    "monthly_marketing_cost": "marketing",
    "equipment_depreciation": "equipment_depreciation",
}


def fixed_cost_breakdown(project: Project) -> Dict[str, float]:
    """Monthly fixed costs: rent, core labor, marketing and equipment depreciation."""
    settings = get_settings()
    return {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": project.initial_investment / settings.depreciation_months,
    }


def _tiered_rates(project: Project, monthly_revenue: float, daily_orders: float) -> Dict[str, float]:
    """Variable cost rates after applying bulk-purchase and delivery-subsidy tiers."""
    ingredient = project.ingredient_cost_ratio
    for threshold, multiplier in INGREDIENT_BULK_TIERS:
        if monthly_revenue >= threshold:
            ingredient = project.ingredient_cost_ratio * multiplier
            break
    platform = project.platform_fee_rate
    if daily_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD:
        platform = max(0.0, platform - DELIVERY_SUBSIDY_FEE_REDUCTION)
    return {
        "ingredient_cost_ratio": ingredient,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": platform,
    }


def _net_profit_with(
    price: float,
    orders: float,
    rates: Dict[str, float],
    fixed: Dict[str, float],
    days: int,
) -> float:
    revenue = price * orders * days
    variable = revenue * sum(rates.values())
    return revenue - variable - sum(fixed.values())


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure and profitability for the predicted order volume.

    Returns a dict with (among others) predicted_daily_orders, avg_item_price,
    gross_profit_margin, net_profit (monthly), payback_period_months. No value is
    None; an unreachable payback is reported as infinity.
    """
    settings = get_settings()
    days = settings.operating_days_per_month

    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("effective_price", project.avg_item_price))

    monthly_revenue = price * orders * days
    rates = _tiered_rates(project, monthly_revenue, orders)
    var_ratio = sum(rates.values())
    monthly_variable = monthly_revenue * var_ratio
    contribution_monthly = monthly_revenue - monthly_variable

    fixed = fixed_cost_breakdown(project)
    fixed_total = sum(fixed.values())
    net_profit = contribution_monthly - fixed_total

    contribution_per_order = price * (1.0 - var_ratio)
    gross_margin = 1.0 - rates["ingredient_cost_ratio"] - rates["packaging_cost_ratio"]

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = INF

    if contribution_per_order > 0:
        break_even_orders = fixed_total / (contribution_per_order * days)
    else:
        break_even_orders = INF

    category_contrib = {
        name: round(contribution_per_order * ratio, 4)
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": fixed_total,
        "fixed_cost_breakdown": fixed,
        "variable_cost_ratio": var_ratio,
        "applied_rates": rates,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_orders,
        "category_unit_contribution": category_contrib,
        "operating_days_per_month": days,
        "weekly_order_curve": prediction_results.get("weekly_order_curve", {}),
        "weekday_orders": prediction_results.get("weekday_orders", orders),
        "weekend_orders": prediction_results.get("weekend_orders", orders),
        "holiday_orders": prediction_results.get("holiday_orders", orders),
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and generate suggestions.

    Each factor is raised by 10%. ``sensitivity_analysis`` contains
    (factor name, change in monthly net profit) pairs sorted by absolute impact.
    """
    days = int(analysis_results.get("operating_days_per_month", get_settings().operating_days_per_month))
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    rates = dict(analysis_results["applied_rates"])
    fixed = dict(analysis_results["fixed_cost_breakdown"])
    up = 1.0 + SENSITIVITY_STEP

    base = _net_profit_with(price, orders, rates, fixed, days)

    def bumped(d: Dict[str, float], key: str) -> Dict[str, float]:
        out = dict(d)
        out[key] = out[key] * up
        return out

    impacts: List[Tuple[str, float]] = []
    impacts.append(("avg_item_price", _net_profit_with(price * up, orders, rates, fixed, days) - base))
    impacts.append(("daily_orders", _net_profit_with(price, orders * up, rates, fixed, days) - base))
    for key in ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate"):
        impacts.append((key, _net_profit_with(price, orders, bumped(rates, key), fixed, days) - base))
    for factor_name, fixed_key in FIXED_COST_KEYS.items():
        impacts.append((factor_name, _net_profit_with(price, orders, rates, bumped(fixed, fixed_key), days) - base))

    impacts = [(name, round(float(delta), 2)) for name, delta in impacts]
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project: Project, a: dict, impacts: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(a["monthly_revenue"])
    net = float(a["net_profit"])
    payback = float(a["payback_period_months"])
    orders = float(a["predicted_daily_orders"])
    be = float(a["break_even_daily_orders"])
    fixed = a["fixed_cost_breakdown"]

    if net <= 0:
        suggestions.append(
            "Monthly net profit is negative under current assumptions: reduce fixed costs "
            "or raise order volume before committing the investment."
        )
    if math.isinf(payback):
        suggestions.append("The store does not pay back its initial investment under current assumptions.")
    elif payback > 24:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the 24-month target; "
            "review the investment size and cost base."
        )

    ingredient = a["applied_rates"]["ingredient_cost_ratio"]
    if ingredient > BENCHMARKS_INGREDIENT_HIGH:
        suggestions.append(
            f"Ingredient cost ratio {ingredient:.1%} is above the 38% benchmark; "
            "negotiate bulk purchasing or tighten portion control."
        )

    if revenue > 0:
        rent_share = fixed["rent"] / revenue
        labor_share = fixed["core_labor"] / revenue
        if rent_share > 0.10:
            suggestions.append(
                f"Rent takes {rent_share:.1%} of revenue (benchmark <= 10%); consider a lower-cost site."
            )
        if labor_share > 0.30:
            suggestions.append(
                f"Core labor takes {labor_share:.1%} of revenue (benchmark <= 30%); optimise staffing schedules."
            )

    if math.isfinite(be) and orders > 0:
        margin = (orders - be) / orders
        if margin < 0.2:
            suggestions.append(
                f"Safety margin over break-even is only {margin:.1%}; "
                "a small drop in orders would cause losses."
            )

    if impacts:
        top_name, top_delta = impacts[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} (a 10% change moves monthly net profit by {top_delta:,.2f}). "
            "Prioritise monitoring and control of this factor."
        )

    if not suggestions:
        suggestions.append("Current assumptions show a healthy profile; continue monitoring key metrics.")
    return suggestions


BENCHMARKS_INGREDIENT_HIGH = 0.38
