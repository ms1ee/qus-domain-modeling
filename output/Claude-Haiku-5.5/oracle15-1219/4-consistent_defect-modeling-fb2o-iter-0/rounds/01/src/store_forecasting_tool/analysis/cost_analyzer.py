"""Cost structure, contribution margin, break-even, sensitivity and suggestions."""

from __future__ import annotations

import copy
import math

from ..core.benchmarks import get_benchmark
from .prediction_engine import predict_daily_orders, subsidized_unit_price

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# Tiered cost structures: (monthly revenue threshold, discount rate)
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = ((30000.0, 0.03), (60000.0, 0.06))
PLATFORM_FEE_TIERS: tuple[tuple[float, float], ...] = ((80000.0, 0.10),)

CATEGORY_PRICE_INDEX: dict[str, float] = {
    "beverage": 0.4,
    "drink": 0.4,
    "snack": 0.7,
    "dessert": 0.6,
    "set": 1.3,
    "meal": 1.2,
    "main": 1.2,
}

# Parameters analysed in the order they are entered in the project.
SENSITIVITY_FACTORS: tuple[str, ...] = (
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
    "subsidy_rate",
)
SENSITIVITY_PERTURBATION = 0.10


def _tier_discount(value: float, tiers: tuple[tuple[float, float], ...]) -> float:
    discount = 0.0
    for threshold, rate in tiers:
        if value >= threshold:
            discount = max(discount, rate)
    return discount


def _effective_ratios(project, monthly_revenue: float) -> dict[str, float]:
    ingredient = project.ingredient_cost_ratio * (1.0 - _tier_discount(monthly_revenue, INGREDIENT_BULK_TIERS))
    platform = project.platform_fee_rate * (1.0 - _tier_discount(monthly_revenue, PLATFORM_FEE_TIERS))
    return {
        "ingredient": ingredient,
        "packaging": project.packaging_cost_ratio,
        "commission": project.commission_rate,
        "platform_fee": platform,
    }


def _monthly_profile(project, orders: float, price: float) -> dict:
    revenue = max(orders, 0.0) * price * DAYS_PER_MONTH
    ratios = _effective_ratios(project, revenue)
    variable = {
        "ingredient": revenue * ratios["ingredient"],
        "packaging": revenue * ratios["packaging"],
        "commission": revenue * ratios["commission"],
        "platform_fee": revenue * ratios["platform_fee"],
    }
    fixed = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    variable_total = sum(variable.values())
    fixed_total = sum(fixed.values())
    return {
        "revenue": revenue,
        "ratios": ratios,
        "variable": variable,
        "fixed": fixed,
        "variable_total": variable_total,
        "fixed_total": fixed_total,
        "gross_profit": revenue - variable["ingredient"] - variable["packaging"],
        "net_profit": revenue - variable_total - fixed_total,
    }


def _unit_economics(project, price: float, monthly_revenue: float) -> tuple[float, float, dict[str, float]]:
    ratios = _effective_ratios(project, monthly_revenue)
    variable_ratio = sum(ratios.values())
    unit_contribution = price * (1.0 - variable_ratio)
    rate = unit_contribution / price if price > 0 else 0.0
    return unit_contribution, rate, ratios


def _category_index(name: str) -> float:
    lowered = name.lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lowered:
            return index
    return 1.0


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Monthly P&L, KPIs, contribution margin and break-even for the forecast."""
    orders = float(prediction_results["average_daily_orders"])
    price = float(prediction_results.get("subsidized_unit_price", subsidized_unit_price(project)))

    profile = _monthly_profile(project, orders, price)
    revenue = profile["revenue"]
    unit_contribution, cm_rate, ratios = _unit_economics(project, price, revenue)
    fixed_total = profile["fixed_total"]
    net_profit = profile["net_profit"]

    gross_margin = profile["gross_profit"] / revenue if revenue > 0 else 0.0
    net_margin = net_profit / revenue if revenue > 0 else 0.0
    if net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = float("inf")
    if unit_contribution > 0:
        break_even = fixed_total / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even = float("inf")

    variable_ratio = sum(ratios.values())
    category_contributions = {
        name: round(price * _category_index(name) * (1.0 - variable_ratio), 2)
        for name in project.categories
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "monthly_revenue": revenue,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": cm_rate,
        "break_even_daily_orders": break_even,
        "monthly_fixed_costs": fixed_total,
        "monthly_variable_costs": profile["variable_total"],
        "fixed_cost_breakdown": profile["fixed"],
        "variable_cost_breakdown": profile["variable"],
        "category_contributions": category_contributions,
    }


def build_break_even_curve(analysis_results: dict, points: int = 60) -> tuple[list[float], list[float]]:
    """Monthly net profit for a range of daily order volumes (for break-even charts)."""
    unit = float(analysis_results["unit_contribution"])
    fixed = float(analysis_results["monthly_fixed_costs"])
    predicted = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])

    upper = max(predicted * 2.0, 1.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    step = upper / (points - 1)
    orders = [i * step for i in range(points)]
    profits = [o * unit * DAYS_PER_MONTH - fixed for o in orders]
    return orders, profits


def _sensitivity_impacts(project, base_net: float) -> list[tuple[str, float]]:
    denominator = abs(base_net) if abs(base_net) > 1e-9 else 1.0
    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = getattr(project, factor)
        nets: list[float] = []
        for direction in (1.0 + SENSITIVITY_PERTURBATION, 1.0 - SENSITIVITY_PERTURBATION):
            variant = copy.copy(project)
            setattr(variant, factor, original * direction)
            prediction = predict_daily_orders(variant)
            nets.append(analyze_costs_and_profits(variant, prediction)["net_profit"])
        spread = abs(nets[0] - nets[1]) / 2.0
        impacts.append((factor, round(spread / denominator, 6)))
    return impacts


def _build_suggestions(project, results: dict, impacts: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    revenue = float(results["monthly_revenue"])
    fixed = results["fixed_cost_breakdown"]
    gross_margin = float(results["gross_profit_margin"])
    payback = float(results["payback_period_months"])
    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])

    if revenue <= 0:
        suggestions.append("No revenue is forecast; review traffic, exposure and conversion assumptions "
                           "before committing investment.")

    bm_margin = get_benchmark("gross_profit_margin")
    if gross_margin < bm_margin:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} is below the {bm_margin:.0%} benchmark; renegotiate "
            "ingredient supply and tighten portioning to reduce food cost.")

    bm_ingredient = get_benchmark("ingredient_cost_ratio")
    if project.ingredient_cost_ratio > bm_ingredient:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the {bm_ingredient:.0%} "
            f"benchmark; use bulk purchasing to reach the first ingredient discount tier "
            f"(monthly revenue of {INGREDIENT_BULK_TIERS[0][0]:,.0f}).")

    if revenue > 0:
        rent_ratio = fixed["rent"] / revenue
        labor_ratio = fixed["labor"] / revenue
        bm_rent = get_benchmark("rent_to_revenue")
        bm_labor = get_benchmark("labor_to_revenue")
        if rent_ratio > bm_rent:
            suggestions.append(
                f"Rent takes {rent_ratio:.1%} of revenue versus the {bm_rent:.0%} benchmark; negotiate "
                "lease terms or review the site's traffic-to-rent ratio.")
        if labor_ratio > bm_labor:
            suggestions.append(
                f"Labor takes {labor_ratio:.1%} of revenue versus the {bm_labor:.0%} benchmark; adjust "
                "shift scheduling using the weekday and holiday fluctuation curves.")

    bm_payback = get_benchmark("payback_period_months")
    if not math.isfinite(payback):
        suggestions.append("The investment is not paid back under the current assumptions; reduce fixed "
                           "costs or increase order volume.")
    elif payback > bm_payback:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {bm_payback:.0f}-month benchmark; "
            "prioritise cost reduction and volume growth to shorten recovery.")

    if math.isfinite(break_even) and predicted > 0 and predicted < break_even * 1.2:
        suggestions.append(
            f"Forecast volume ({predicted:.0f} orders/day) leaves little margin over break-even "
            f"({break_even:.0f} orders/day); invest in exposure and in-store conversion.")

    if impacts:
        top_factor = max(impacts, key=lambda item: item[1])[0]
        suggestions.append(
            f"Profit is most sensitive to '{top_factor}'; monitor and manage this driver closely.")

    padding = [
        "Use platform subsidies selectively and review their return on investment monthly, since "
        "subsidies lower the unit price.",
        "Shift the category mix toward higher-margin items to raise contribution margin per order.",
        "Track weekday, weekend and holiday order curves to schedule inventory and staffing.",
    ]
    for item in padding:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)

    return suggestions[:5]


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Sensitivity of monthly net profit to +/-10% changes in each key parameter.

    Returns:
        "sensitivity_analysis": list of (factor name, impact) pairs ranked by degree of impact
            (highest first). Impact is the average relative change in net profit per 10% change
            in the factor.
        "suggestions": 3-5 data-driven improvement suggestions.
    """
    base_net = float(analysis_results["net_profit"])
    impacts = _sensitivity_impacts(project, base_net)
    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranked)
    return {
        "sensitivity_analysis": ranked,
        "suggestions": suggestions,
    }
