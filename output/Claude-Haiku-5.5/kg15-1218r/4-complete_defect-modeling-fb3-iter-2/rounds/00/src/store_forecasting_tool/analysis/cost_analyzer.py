"""Cost structure analysis, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math

from ..core.config import (
    BENCHMARKS,
    BENCHMARK_DEVIATION_TOLERANCE,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_TIERS,
    DEPRECIATION_MONTHS,
    INGREDIENT_BULK_TIERS,
    PAYBACK_WARNING_MONTHS,
    SENSITIVITY_SHIFT,
)
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

SENSITIVITY_FACTORS = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
    "subsidy_rate",
    "price_elasticity",
    "category_factor",
)


def _tier_discount(value: float, tiers) -> float:
    discount = 0.0
    for threshold, rate in tiers:
        if value >= threshold:
            discount = rate
    return discount


def _r(value: float, digits: int = 2) -> float:
    if math.isinf(value) or math.isnan(value):
        return value
    return round(value, digits)


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute cost structure, margins, net profit, payback and break-even."""
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["customer_unit_price"])

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    # Tiered cost structures
    ingredient_discount = _tier_discount(monthly_revenue, INGREDIENT_BULK_TIERS)
    delivery_discount = _tier_discount(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    # Variable costs per order (ingredient, packaging, commission, platform fee)
    ingredient_per_order = price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_per_order = price * project.packaging_cost_ratio
    commission_per_order = price * project.commission_rate
    platform_per_order = price * project.platform_fee_rate * (1.0 - delivery_discount)
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )

    unit_contribution = price - variable_per_order
    contribution_margin_rate = unit_contribution / price if price > 0 else 0.0

    # Fixed monthly costs (rent, labor, marketing, equipment depreciation)
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )
    monthly_variable = monthly_orders * variable_per_order
    monthly_cost = monthly_fixed + monthly_variable

    net_profit = monthly_revenue - monthly_cost
    gross_profit = monthly_revenue - monthly_orders * (ingredient_per_order + packaging_per_order)
    gross_profit_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    payback = project.initial_investment / net_profit if net_profit > 0 else float("inf")

    if unit_contribution > 0:
        break_even_daily = monthly_fixed / (unit_contribution * DAYS_PER_MONTH)
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * price
    else:
        break_even_daily = float("inf")
        break_even_revenue = float("inf")

    return {
        "predicted_daily_orders": _r(orders),
        "avg_item_price": _r(price),
        "gross_profit_margin": _r(gross_profit_margin, 4),
        "net_profit": _r(net_profit),
        "payback_period_months": _r(payback),
        "monthly_revenue": _r(monthly_revenue),
        "monthly_fixed_cost": _r(monthly_fixed),
        "monthly_variable_cost": _r(monthly_variable),
        "variable_cost_per_order": _r(variable_per_order),
        "fixed_cost_breakdown": {
            "rent": _r(project.monthly_rent),
            "labor": _r(project.monthly_labor_cost),
            "marketing": _r(project.monthly_marketing_cost),
            "equipment_depreciation": _r(depreciation),
        },
        "variable_cost_breakdown_per_order": {
            "ingredient": _r(ingredient_per_order),
            "packaging": _r(packaging_per_order),
            "commission": _r(commission_per_order),
            "platform_fee": _r(platform_per_order),
        },
        "ingredient_bulk_discount": _r(ingredient_discount, 4),
        "delivery_subsidy_discount": _r(delivery_discount, 4),
        "unit_contribution": _r(unit_contribution),
        "contribution_margin_rate": _r(contribution_margin_rate, 4),
        "break_even_daily_orders": _r(break_even_daily),
        "break_even_monthly_revenue": _r(break_even_revenue),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank drivers by the absolute change in monthly net profit caused by a 10% shift.

    Returns:
        {"suggestions": [str, ...],
         "sensitivity_analysis": [(factor name, impact as float), ...]} sorted by impact descending.
    """
    base_net = _net_profit_for(project)

    ranking: list[tuple[str, float]] = []
    for attribute in SENSITIVITY_FACTORS:
        trial = copy.deepcopy(project)
        original = float(getattr(trial, attribute))
        shifted = original * (1.0 + SENSITIVITY_SHIFT) if original != 0 else SENSITIVITY_SHIFT
        setattr(trial, attribute, shifted)
        impact = abs(_net_profit_for(trial) - base_net)
        ranking.append((attribute, round(float(impact), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(project: Project, results: dict, ranking: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    margin = float(results["gross_profit_margin"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.2f}); reduce fixed costs (rent, labor, marketing) "
            "or increase order volume before committing investment."
        )
    elif math.isinf(payback):
        suggestions.append("The store does not pay back its investment under the current parameters.")
    elif payback > PAYBACK_WARNING_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds {PAYBACK_WARNING_MONTHS} months; "
            "review pricing, cost ratios and fixed costs."
        )

    if math.isfinite(break_even):
        if break_even > orders:
            suggestions.append(
                f"Predicted daily orders ({orders:.1f}) are below break-even ({break_even:.1f}); "
                "improve exposure or conversion."
            )
        elif orders > 0:
            suggestions.append(
                f"Safety margin above break-even is {(orders - break_even) / orders:.1%} of predicted orders."
            )
    else:
        suggestions.append("Unit contribution is non-positive; no break-even volume exists at current prices.")

    if margin < 0.5:
        suggestions.append(f"Gross profit margin is {margin:.1%}; review ingredient and packaging costs.")

    tolerance = 1.0 + BENCHMARK_DEVIATION_TOLERANCE
    ingredient_bm = BENCHMARKS["ingredient_cost_ratio"][2]
    if project.ingredient_cost_ratio > ingredient_bm * tolerance:
        suggestions.append(
            "Ingredient cost ratio is above benchmark; negotiate bulk purchasing to reach the tiered discounts."
        )
    commission_bm = BENCHMARKS["commission_rate"][2]
    if project.commission_rate > commission_bm * tolerance:
        suggestions.append("Platform commission is above benchmark; consider direct ordering channels.")
    if project.subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy rate of {project.subsidy_rate:.0%} materially reduces customer unit price; "
            "use subsidies selectively."
        )

    if ranking:
        suggestions.append(
            f"Most sensitive driver: {ranking[0][0]}; prioritise monitoring and control of this factor."
        )

    if not suggestions:
        suggestions.append("All indicators are within acceptable ranges; keep monitoring performance.")
    return suggestions
