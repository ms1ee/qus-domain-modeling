"""Cost structure, contribution margin, break-even, sensitivity and suggestions."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# Bulk ingredient purchasing tiers: (monthly revenue threshold, ingredient cost discount)
INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((150000.0, 0.03), (300000.0, 0.06))
# Delivery subsidy: reached monthly orders -> platform fee discount
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 6000.0
DELIVERY_SUBSIDY_DISCOUNT = 0.20
SCENARIO_POINTS = 9
SENSITIVITY_STEP = 0.10

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer flow"),
    ("conversion_rate", "In-store conversion rate"),
    ("subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity coefficient"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)
RATIO_ATTRS = {
    "conversion_rate", "subsidy_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "commission_rate", "platform_fee_rate",
}


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _ingredient_discount(monthly_revenue: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            discount = rate
    return discount


def _financials_for_orders(project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Monthly P&L for a given daily order volume and customer unit price."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    discount = _ingredient_discount(revenue)
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - discount)
    ingredient_cost = revenue * ingredient_rate
    packaging_cost = revenue * project.packaging_cost_ratio
    commission_cost = revenue * project.commission_rate

    delivery_applied = monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD
    platform_rate = project.platform_fee_rate * (
        1.0 - DELIVERY_SUBSIDY_DISCOUNT if delivery_applied else 1.0
    )
    platform_fee = revenue * platform_rate

    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_fee

    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    net_profit = revenue - variable_costs - fixed_costs

    variable_rate = ingredient_rate + project.packaging_cost_ratio + project.commission_rate + platform_rate
    unit_contribution = unit_price * (1.0 - variable_rate)

    return {
        "monthly_revenue": revenue,
        "ingredient_discount": discount,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee": platform_fee,
        "delivery_subsidy_applied": delivery_applied,
        "variable_costs": variable_costs,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_costs": fixed_costs,
        "gross_profit": gross_profit,
        "gross_profit_margin": _safe_ratio(gross_profit, revenue) * 100.0,
        "net_profit": net_profit,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": _safe_ratio(unit_contribution, unit_price),
    }


def compute_financials(project, prediction: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Monthly financials of a project at its forecast order volume."""
    pred = prediction if prediction is not None else predict_daily_orders(project)
    return _financials_for_orders(
        project, float(pred["average_daily_orders"]), float(pred["customer_unit_price"])
    )


def _profit_at(project, daily_orders: float, unit_price: float) -> float:
    return _financials_for_orders(project, daily_orders, unit_price)["net_profit"]


def _payback_months(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return float("inf")
    return initial_investment / net_profit


def _break_even_daily_orders(project, unit_price: float, hint: float) -> float:
    """Smallest daily order volume with non-negative monthly net profit (bisection)."""
    if unit_price <= 0:
        return float("inf")
    if _profit_at(project, 0.0, unit_price) >= 0:
        return 0.0
    high = max(hint, 1.0) * 2.0
    found = False
    for _ in range(80):
        if _profit_at(project, high, unit_price) >= 0:
            found = True
            break
        high *= 2.0
    if not found:
        return float("inf")
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if _profit_at(project, mid, unit_price) >= 0:
            high = mid
        else:
            low = mid
    return high


def _break_even_scenarios(project, unit_price: float, daily_orders: float,
                          break_even: float) -> List[Tuple[float, float]]:
    upper = max(daily_orders * 1.5, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    points = [upper * i / (SCENARIO_POINTS - 1) for i in range(SCENARIO_POINTS)]
    return [
        (round(volume, 2), round(_profit_at(project, volume, unit_price), 2))
        for volume in points
    ]


def analyze_costs_and_profits(project, prediction_results: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Cost structure, profitability, payback and break-even analysis."""
    prediction = prediction_results if prediction_results is not None else predict_daily_orders(project)
    unit_price = float(prediction["customer_unit_price"])
    daily_orders = float(prediction["average_daily_orders"])

    fin = _financials_for_orders(project, daily_orders, unit_price)
    break_even_daily = _break_even_daily_orders(project, unit_price, max(daily_orders, 1.0))
    if math.isfinite(break_even_daily):
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * unit_price
    else:
        break_even_revenue = float("inf")
    scenarios = _break_even_scenarios(project, unit_price, daily_orders, break_even_daily)
    payback = _payback_months(project.initial_investment, fin["net_profit"])

    category_contributions: Dict[str, Dict[str, float]] = {}
    for name, ratio in project.categories.items():
        influence = project.category_influences.get(name, 1.0)
        category_contributions[name] = {
            "share": ratio,
            "unit_contribution": fin["unit_contribution"] * influence,
            "contribution_margin_ratio": fin["contribution_margin_ratio"],
        }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": fin["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_gross_profit": fin["gross_profit"],
        "monthly_variable_costs": fin["variable_costs"],
        "monthly_fixed_costs": fin["fixed_costs"],
        "cost_structure": {
            "variable": {
                "ingredient": fin["ingredient_cost"],
                "packaging": fin["packaging_cost"],
                "commission": fin["commission_cost"],
                "platform_fee": fin["platform_fee"],
            },
            "fixed": {
                "rent": fin["rent"],
                "labor": fin["labor"],
                "marketing": fin["marketing"],
                "depreciation": fin["depreciation"],
            },
        },
        "unit_contribution": fin["unit_contribution"],
        "contribution_margin_ratio": fin["contribution_margin_ratio"],
        "category_contributions": category_contributions,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "break_even_scenarios": scenarios,
        "ingredient_tier_discount": fin["ingredient_discount"],
        "delivery_subsidy_applied": fin["delivery_subsidy_applied"],
        "time_period_curves": prediction.get("time_period_curves", {}),
    }


def perform_sensitivity_analysis(project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by the absolute change in monthly net profit for a +10% change."""
    base_profit = compute_financials(project)["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for attr, label in SENSITIVITY_FACTORS:
        original = float(getattr(project, attr))
        new_value = original * (1.0 + SENSITIVITY_STEP)
        if attr in RATIO_ATTRS:
            new_value = min(new_value, 1.0)
        trial = copy.deepcopy(project)
        setattr(trial, attr, new_value)
        profit = compute_financials(trial)["net_profit"]
        impacts.append((label, abs(profit - base_profit)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project, analysis: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net_profit = float(analysis.get("net_profit", 0.0))
    revenue = float(analysis.get("monthly_revenue", 0.0))
    payback = float(analysis.get("payback_period_months", float("inf")))
    gross_margin = float(analysis.get("gross_profit_margin", 0.0))

    if net_profit < 0:
        suggestions.append(
            "Monthly net profit is negative: reduce fixed costs (rent, labor, marketing) "
            "or raise order volume before committing investment."
        )
    if math.isinf(payback):
        suggestions.append("The store does not pay back under current assumptions; revisit pricing and cost structure.")
    elif payback > BENCHMARKS["payback_months"][1]:
        suggestions.append(
            f"Payback period is {payback:.1f} months, above the {BENCHMARKS['payback_months'][1]:.0f}-month benchmark."
        )

    low, high, _ = BENCHMARKS["gross_profit_margin"]
    if gross_margin < low:
        suggestions.append(f"Gross profit margin {gross_margin:.1f}% is below the {low:.0f}% benchmark; review pricing or ingredient cost.")

    low, high, _ = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > high:
        suggestions.append("Ingredient cost ratio exceeds benchmark; negotiate supplier contracts or bulk-purchase tiers.")

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        if rent_ratio > BENCHMARKS["rent_ratio"][1]:
            suggestions.append(f"Rent is {rent_ratio:.1%} of revenue, above the {BENCHMARKS['rent_ratio'][1]:.0%} benchmark.")
        if labor_ratio > BENCHMARKS["labor_ratio"][1]:
            suggestions.append(f"Labor is {labor_ratio:.1%} of revenue, above the {BENCHMARKS['labor_ratio'][1]:.0%} benchmark; optimise staffing.")

    if float(analysis.get("ingredient_tier_discount", 0.0)) == 0.0:
        suggestions.append(
            f"Reach monthly revenue of {INGREDIENT_TIERS[0][0]:,.0f} to unlock the bulk-ingredient discount."
        )
    if not analysis.get("delivery_subsidy_applied", False):
        suggestions.append(
            f"Reach {DELIVERY_SUBSIDY_ORDER_THRESHOLD:,.0f} monthly orders to unlock the delivery platform fee subsidy."
        )
    if ranking and ranking[0][1] > 0:
        suggestions.append(
            f"Most sensitive factor: {ranking[0][0]}; prioritise monitoring and optimising it."
        )
    if not suggestions:
        suggestions.append("Key indicators are within industry benchmark ranges; proceed with the plan and monitor monthly.")
    return suggestions
