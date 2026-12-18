"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from ..core.config import (
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_TIERS,
    DEPRECIATION_YEARS,
    INGREDIENT_BULK_TIERS,
)
from ..core.project_models import Project
from ..core.validation import benchmark_checks
from .prediction_engine import effective_unit_price, predict_daily_orders

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer flow"),
    ("conversion_rate", "Order conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("subsidy_rate", "Platform subsidy rate"),
)
SENSITIVITY_SHIFT = 0.10
BREAK_EVEN_POINTS = 11

_ADVICE = {
    "gross_profit_margin": (
        "Gross profit margin {actual} is below the {bench} benchmark; negotiate "
        "ingredient and packaging costs or review menu pricing."
    ),
    "net_profit_margin": (
        "Net profit margin {actual} is below the {bench} benchmark; review rent, "
        "labor and marketing budgets."
    ),
    "ingredient_cost_ratio": (
        "Ingredient cost ratio {actual} exceeds the {bench} benchmark; consider bulk "
        "purchasing or a leaner menu."
    ),
    "rent_to_revenue": (
        "Rent accounts for {actual} of revenue, above the {bench} benchmark; review "
        "the lease terms or the store location."
    ),
    "labor_to_revenue": (
        "Labor cost accounts for {actual} of revenue, above the {bench} benchmark; "
        "optimise staffing schedules."
    ),
    "payback_period_months": (
        "Payback period {actual} exceeds the {bench} benchmark; consider reducing the "
        "initial investment or raising order volume."
    ),
}


def _finite_or_zero(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _margin(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _ratio(numerator: float, denominator: float) -> float:
    if denominator > 0:
        return numerator / denominator
    return math.inf if numerator > 0 else 0.0


def _payback_months(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit > 0:
        return investment / net_profit
    return math.inf


def tier_discount(monthly_orders: float, tiers: Sequence[Tuple[float, float, str]]) -> float:
    """Highest discount rate whose order threshold is reached."""
    rate = 0.0
    for threshold, discount, _ in tiers:
        if monthly_orders >= threshold:
            rate = max(rate, discount)
    return rate


def monthly_fixed_costs(project: Project) -> Dict[str, float]:
    """Fixed monthly costs including equipment depreciation."""
    depreciation = project.initial_investment / (DEPRECIATION_YEARS * 12)
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    return {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "total": rent + labor + marketing + depreciation,
    }


def unit_economics(project: Project, daily_orders: float) -> Dict[str, float]:
    """Per-order price, variable costs and contribution after tiered discounts."""
    price = effective_unit_price(project)
    monthly_orders = max(daily_orders, 0.0) * DAYS_PER_MONTH
    ingredient_discount = tier_discount(monthly_orders, INGREDIENT_BULK_TIERS)
    platform_discount = tier_discount(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient = price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = price * project.packaging_cost_ratio
    commission = price * project.commission_rate
    platform_fee = price * project.platform_fee_rate * (1.0 - platform_discount)
    variable = ingredient + packaging + commission + platform_fee
    return {
        "price": price,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission": commission,
        "platform_fee": platform_fee,
        "ingredient_discount": ingredient_discount,
        "platform_discount": platform_discount,
        "variable_cost_per_order": variable,
        "contribution_per_order": price - variable,
    }


def monthly_profit(project: Project, daily_orders: float) -> Dict[str, float]:
    """Monthly profit structure for a given average daily order volume."""
    unit = unit_economics(project, daily_orders)
    monthly_orders = max(daily_orders, 0.0) * DAYS_PER_MONTH
    revenue = monthly_orders * unit["price"]
    variable_total = monthly_orders * unit["variable_cost_per_order"]
    fixed_total = monthly_fixed_costs(project)["total"]
    gross_profit = revenue - monthly_orders * (unit["ingredient_cost"] + unit["packaging_cost"])
    net_profit = revenue - variable_total - fixed_total
    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_variable_cost": variable_total,
        "monthly_fixed_costs": fixed_total,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
    }


def break_even_daily_orders(project: Project, daily_orders: float) -> float:
    """Average daily orders at which monthly net profit equals zero."""
    unit = unit_economics(project, daily_orders)
    contribution = unit["contribution_per_order"]
    fixed_total = monthly_fixed_costs(project)["total"]
    if contribution <= 0:
        return math.inf
    return fixed_total / (DAYS_PER_MONTH * contribution)


def build_break_even_scenarios(
    project: Project,
    predicted_daily_orders: float,
    break_even: float = math.inf,
    points: int = BREAK_EVEN_POINTS,
) -> List[Tuple[float, float]]:
    """(average daily orders, monthly net profit) pairs for the break-even chart."""
    upper = 2.0 * max(predicted_daily_orders, 0.0)
    if math.isfinite(break_even):
        upper = max(upper, 1.5 * break_even)
    if upper <= 0:
        upper = 100.0
    step = upper / (points - 1)
    scenarios: List[Tuple[float, float]] = []
    for i in range(points):
        orders = round(i * step, 2)
        net = monthly_profit(project, orders)["net_profit"]
        scenarios.append((orders, round(net, 2)))
    return scenarios


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Compute profitability KPIs for the predicted order volume."""
    daily = _finite_or_zero(prediction_results.get("predicted_daily_orders", 0.0))
    unit = unit_economics(project, daily)
    fixed = monthly_fixed_costs(project)
    profit = monthly_profit(project, daily)
    revenue = profit["monthly_revenue"]
    net = profit["net_profit"]
    break_even = break_even_daily_orders(project, daily)
    price = unit["price"]

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "list_avg_item_price": float(project.avg_item_price),
        "subsidy_rate": float(project.subsidy_rate),
        "monthly_orders": profit["monthly_orders"],
        "monthly_revenue": revenue,
        "monthly_variable_cost": profit["monthly_variable_cost"],
        "monthly_fixed_costs": fixed["total"],
        "monthly_rent": fixed["rent"],
        "monthly_labor_cost": fixed["labor"],
        "monthly_marketing_cost": fixed["marketing"],
        "monthly_depreciation": fixed["depreciation"],
        "ingredient_cost_per_order": unit["ingredient_cost"],
        "packaging_cost_per_order": unit["packaging_cost"],
        "commission_per_order": unit["commission"],
        "platform_fee_per_order": unit["platform_fee"],
        "variable_cost_per_order": unit["variable_cost_per_order"],
        "contribution_per_order": unit["contribution_per_order"],
        "ingredient_discount": unit["ingredient_discount"],
        "platform_discount": unit["platform_discount"],
        "ingredient_cost_ratio": _margin(unit["ingredient_cost"], price),
        "gross_profit": profit["gross_profit"],
        "gross_profit_margin": _margin(profit["gross_profit"], revenue),
        "net_profit": net,
        "net_profit_margin": _margin(net, revenue),
        "payback_period_months": _payback_months(project.initial_investment, net),
        "rent_to_revenue": _ratio(fixed["rent"], revenue),
        "labor_to_revenue": _ratio(fixed["labor"], revenue),
        "break_even_daily_orders": break_even,
        "break_even_scenarios": build_break_even_scenarios(project, daily, break_even),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """One-at-a-time sensitivity of monthly net profit to a +/-10% change per factor.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, impact), ...]}``
    where impact is the largest absolute change in monthly net profit, sorted
    from most to least sensitive.
    """
    base_net = _net_profit_for(project)

    ranking: List[Tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        if base_value == 0:
            ranking.append((label, 0.0))
            continue
        impacts = []
        for direction in (1.0 + SENSITIVITY_SHIFT, 1.0 - SENSITIVITY_SHIFT):
            variant = project.copy_with(**{attribute: base_value * direction})
            impacts.append(abs(_net_profit_for(variant) - base_net))
        ranking.append((label, round(max(impacts), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(analysis_results, base_net, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(
    analysis_results: Mapping[str, Any],
    base_net: float,
    ranking: Sequence[Tuple[str, float]],
) -> List[str]:
    suggestions: List[str] = []
    if base_net < 0:
        suggestions.append(
            "Projected monthly net profit is negative; review the cost structure "
            "and volume forecast before opening."
        )
    for check in benchmark_checks(analysis_results):
        if check["passed"]:
            continue
        metric = check["metric"]
        actual = check["actual"]
        bench = check["benchmark"]
        if metric == "payback_period_months":
            if math.isinf(actual):
                suggestions.append(
                    "The store never pays back at the current parameters; reduce the "
                    "initial investment or improve the net profit."
                )
                continue
            actual_text = f"{actual:.1f} months"
            bench_text = f"{bench:.0f} months"
        elif metric in ("gross_profit_margin", "net_profit_margin", "ingredient_cost_ratio",
                        "rent_to_revenue", "labor_to_revenue"):
            actual_text = "n/a" if math.isinf(actual) else f"{actual:.1%}"
            bench_text = f"{bench:.0%}"
        else:
            actual_text = f"{actual}"
            bench_text = f"{bench}"
        suggestions.append(_ADVICE.get(metric, "{actual} vs {bench}").format(
            actual=actual_text, bench=bench_text))

    if ranking and ranking[0][1] > 0:
        suggestions.append(
            f"Most sensitive factor: {ranking[0][0]}; prioritise monitoring and "
            "managing it."
        )
    if not suggestions:
        suggestions.append("All key indicators are within industry benchmarks.")
    return suggestions
