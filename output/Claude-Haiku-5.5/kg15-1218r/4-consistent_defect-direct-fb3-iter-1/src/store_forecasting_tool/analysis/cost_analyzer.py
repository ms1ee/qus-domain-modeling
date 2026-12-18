"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import PARAMETER_ORDER, Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# Bulk-purchasing tiers for ingredients: (minimum daily orders, discount).
INGREDIENT_BULK_TIERS = ((800, 0.10), (400, 0.05))
# Delivery subsidy tier: platform fee reduction when daily orders reach the threshold.
DELIVERY_SUBSIDY_THRESHOLD = 500
DELIVERY_SUBSIDY_DISCOUNT = 0.20
SENSITIVITY_STEP = 0.10
GROSS_MARGIN_TARGET = 65.0
RENT_SHARE_LIMIT = 12.0
LABOR_SHARE_LIMIT = 30.0
CHANNEL_SHARE_LIMIT = 25.0
PAYBACK_TARGET_MONTHS = 24.0


def _ingredient_discount(daily_orders: float) -> float:
    for threshold, discount in INGREDIENT_BULK_TIERS:
        if daily_orders >= threshold:
            return discount
    return 0.0


def _delivery_discount(daily_orders: float) -> float:
    return DELIVERY_SUBSIDY_DISCOUNT if daily_orders >= DELIVERY_SUBSIDY_THRESHOLD else 0.0


def describe_factor(attr: str) -> str:
    """Human-readable label for a parameter name."""
    return attr.replace("_", " ").capitalize()


def _financials(project: Project, daily_orders: float, customer_price: float) -> dict:
    ingredient_disc = _ingredient_discount(daily_orders)
    delivery_disc = _delivery_discount(daily_orders)

    revenue = daily_orders * DAYS_PER_MONTH * customer_price
    ingredient = revenue * float(project.ingredient_cost_ratio) * (1.0 - ingredient_disc)
    packaging = revenue * float(project.packaging_cost_ratio)
    commission = revenue * float(project.commission_rate)
    platform = revenue * float(project.platform_fee_rate) * (1.0 - delivery_disc)

    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS

    variable_total = ingredient + packaging + commission + platform
    fixed_total = rent + labor + marketing + depreciation
    net_profit = revenue - variable_total - fixed_total
    gross_margin = (revenue - ingredient - packaging) / revenue * 100.0 if revenue > 0 else 0.0

    return {
        "revenue": revenue,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform": platform,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "variable_total": variable_total,
        "fixed_total": fixed_total,
        "net_profit": net_profit,
        "gross_margin": gross_margin,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly profitability, gross margin, payback and break-even figures.

    Monetary values are monthly (30 days) unless stated otherwise. No value is None;
    a store that never pays back reports ``payback_period_months = inf``.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    customer_price = float(
        prediction_results.get(
            "customer_unit_price",
            float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate)),
        )
    )
    fin = _financials(project, daily_orders, customer_price)

    base_variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    unit_variable_cost = customer_price * base_variable_ratio
    unit_contribution = customer_price - unit_variable_cost
    fixed_costs = fin["fixed_total"]

    if unit_contribution > 0:
        break_even_orders = fixed_costs / (DAYS_PER_MONTH * unit_contribution)
    else:
        break_even_orders = float("inf")

    net_profit = fin["net_profit"]
    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = float("inf")

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": customer_price,
        "customer_unit_price": customer_price,
        "gross_profit_margin": fin["gross_margin"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": fin["revenue"],
        "monthly_variable_costs": fin["variable_total"],
        "monthly_fixed_costs": fixed_costs,
        "unit_variable_cost": unit_variable_cost,
        "unit_contribution": unit_contribution,
        "break_even_daily_orders": break_even_orders,
        "daily_orders_by_day_type": dict(prediction_results.get("daily_orders_by_day_type", {})),
        "cost_breakdown": {
            "fixed": {
                "rent": fin["rent"],
                "labor": fin["labor"],
                "marketing": fin["marketing"],
                "depreciation": fin["depreciation"],
            },
            "variable": {
                "ingredient": fin["ingredient"],
                "packaging": fin["packaging"],
                "commission": fin["commission"],
                "platform_fee": fin["platform"],
            },
        },
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _perturbed(project: Project, attr: str, factor: float) -> Project:
    value = float(getattr(project, attr))
    return replace(project, **{attr: value * factor})


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    fixed = results.get("cost_breakdown", {}).get("fixed", {})
    variable = results.get("cost_breakdown", {}).get("variable", {})
    orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    payback = float(results.get("payback_period_months", float("inf")))
    day_types = results.get("daily_orders_by_day_type", {})

    if ranking:
        top_label = describe_factor(ranking[0][0])
        suggestions.append(
            f"Most sensitive driver is '{top_label}'; prioritise tracking and optimising it."
        )
    if gross_margin < GROSS_MARGIN_TARGET:
        suggestions.append(
            f"Gross margin is {gross_margin:.1f}%, below the {GROSS_MARGIN_TARGET:.0f}% target; "
            "renegotiate ingredient supply or cut portion waste."
        )
    if revenue > 0:
        rent_share = float(fixed.get("rent", 0.0)) / revenue * 100.0
        labor_share = float(fixed.get("labor", 0.0)) / revenue * 100.0
        channel_share = (float(variable.get("commission", 0.0))
                         + float(variable.get("platform_fee", 0.0))) / revenue * 100.0
        if rent_share > RENT_SHARE_LIMIT:
            suggestions.append(
                f"Rent takes {rent_share:.1f}% of revenue (limit {RENT_SHARE_LIMIT:.0f}%); "
                "review lease terms or sales-linked rent."
            )
        if labor_share > LABOR_SHARE_LIMIT:
            suggestions.append(
                f"Labour takes {labor_share:.1f}% of revenue (limit {LABOR_SHARE_LIMIT:.0f}%); "
                "optimise shift scheduling to demand peaks."
            )
        if channel_share > CHANNEL_SHARE_LIMIT:
            suggestions.append(
                f"Commission and platform fees take {channel_share:.1f}% of revenue; "
                "grow direct in-store traffic to reduce channel dependence."
            )
    if math.isfinite(break_even) and orders < break_even * 1.2:
        suggestions.append(
            f"Predicted {orders:.0f} orders/day is close to break-even ({break_even:.0f}); "
            "invest in exposure and conversion to build a safety margin."
        )
    if math.isinf(payback) or payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            "Payback exceeds 24 months; consider reducing initial investment or fixed costs."
        )
    weekday = float(day_types.get("weekday", 0.0))
    weekend = float(day_types.get("weekend", 0.0))
    if weekday > 0 and weekend / weekday > 1.15:
        suggestions.append(
            "Weekend demand is markedly higher than weekdays; schedule staff and stock for weekend peaks."
        )
    generic = [
        "Use bulk purchasing agreements to reach the ingredient discount tiers.",
        "Run platform threshold promotions to reach the delivery subsidy tier.",
        "Monitor the category mix to keep the product portfolio balanced.",
    ]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank parameters by their impact on monthly net profit (+/-10% perturbation).

    Returns:
        "sensitivity_analysis": list of (factor name, impact) pairs sorted by impact (descending);
            impact is the mean absolute change in monthly net profit per 10% change.
        "suggestions": list of 3-5 actionable improvement suggestions.
    """
    ranking: List[Tuple[str, float]] = []
    for attr in PARAMETER_ORDER:
        if not isinstance(getattr(project, attr), (int, float)):
            continue
        up = _net_profit_for(_perturbed(project, attr, 1.0 + SENSITIVITY_STEP))
        down = _net_profit_for(_perturbed(project, attr, 1.0 - SENSITIVITY_STEP))
        ranking.append((attr, abs(up - down) / 2.0))
    ranking.sort(key=lambda pair: pair[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "sensitivity_analysis": ranking,
        "suggestions": suggestions,
    }
