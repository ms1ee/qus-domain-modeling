"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.settings import get_settings
from .prediction_engine import predict_daily_orders

# Tiered cost structures: (threshold, discount/rebate)
VOLUME_INGREDIENT_TIERS: List[Tuple[float, float]] = [(500.0, 0.08), (300.0, 0.05)]
MONTHLY_REVENUE_REBATE_TIERS: List[Tuple[float, float]] = [(300000.0, 0.02), (150000.0, 0.01)]

SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS: List[Tuple[str, List[str]]] = [
    ("Daily customer traffic", ["daily_customers"]),
    ("Order conversion rate", ["conversion_rate"]),
    ("Average item price", ["avg_item_price"]),
    ("Ingredient cost ratio", ["ingredient_cost_ratio"]),
    ("Packaging cost ratio", ["packaging_cost_ratio"]),
    ("Commission rate", ["commission_rate"]),
    ("Platform fee rate", ["platform_fee_rate"]),
    ("Monthly rent", ["monthly_rent"]),
    ("Monthly labor cost", ["monthly_labor_cost"]),
    ("Monthly marketing cost", ["monthly_marketing_cost"]),
    ("Initial investment", ["initial_investment"]),
]

PAYBACK_TARGET_MONTHS = 24.0
GROSS_MARGIN_TARGET = 0.55
INGREDIENT_RATIO_LIMIT = 0.38
CONVERSION_RATE_FLOOR = 0.20
RENT_SHARE_LIMIT = 0.15
LABOR_SHARE_LIMIT = 0.30


def _tier_value(value: float, tiers: List[Tuple[float, float]]) -> float:
    for threshold, rate in sorted(tiers, key=lambda item: item[0], reverse=True):
        if value >= threshold:
            return rate
    return 0.0


def _financials(project: Project, daily_orders: float) -> Dict[str, float]:
    """Full unit and period economics for a given daily order volume."""
    settings = get_settings()
    days = float(settings.days_per_month)
    orders = max(0.0, float(daily_orders))

    price = float(project.avg_item_price) * (1.0 - settings.subsidy_rate)
    ingredient_discount = _tier_value(orders, VOLUME_INGREDIENT_TIERS)
    monthly_revenue_estimate = price * orders * days
    platform_rebate = _tier_value(monthly_revenue_estimate, MONTHLY_REVENUE_REBATE_TIERS)

    ingredient_u = price * float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_u = price * float(project.packaging_cost_ratio)
    commission_u = price * float(project.commission_rate)
    platform_u = price * float(project.platform_fee_rate) * (1.0 - platform_rebate)
    variable_u = ingredient_u + packaging_u + commission_u + platform_u
    contribution_u = price - variable_u

    depreciation_monthly = (
        float(project.initial_investment) / settings.depreciation_months
        if settings.depreciation_months > 0 else 0.0
    )
    fixed_monthly = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
        + depreciation_monthly
    )
    fixed_daily = fixed_monthly / days

    daily_revenue = orders * price
    daily_ingredient = orders * ingredient_u
    daily_packaging = orders * packaging_u
    daily_commission = orders * commission_u
    daily_platform = orders * platform_u
    gross_profit_daily = daily_revenue - daily_ingredient - daily_packaging
    contribution_daily = orders * contribution_u
    daily_profit = contribution_daily - fixed_daily
    monthly_net = daily_profit * days
    monthly_revenue = daily_revenue * days

    return {
        "days": days,
        "price": price,
        "ingredient_discount": ingredient_discount,
        "platform_rebate": platform_rebate,
        "ingredient_unit": ingredient_u,
        "packaging_unit": packaging_u,
        "commission_unit": commission_u,
        "platform_unit": platform_u,
        "variable_unit": variable_u,
        "contribution_unit": contribution_u,
        "depreciation_monthly": depreciation_monthly,
        "fixed_monthly": fixed_monthly,
        "fixed_daily": fixed_daily,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "daily_ingredient": daily_ingredient,
        "daily_packaging": daily_packaging,
        "daily_commission": daily_commission,
        "daily_platform": daily_platform,
        "gross_profit_daily": gross_profit_daily,
        "contribution_daily": contribution_daily,
        "daily_profit": daily_profit,
        "monthly_net_profit": monthly_net,
    }


def estimate_monthly_net_profit(project: Project, daily_orders: float) -> float:
    """Monthly net profit for an arbitrary daily order volume."""
    return float(_financials(project, daily_orders)["monthly_net_profit"])


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute cost structure, contribution, break-even, profit and payback metrics."""
    orders = float(prediction_results["predicted_daily_orders"])
    fin = _financials(project, orders)
    settings = get_settings()

    monthly_net = fin["monthly_net_profit"]
    initial = float(project.initial_investment)
    if monthly_net > 0:
        payback = initial / monthly_net if initial > 0 else 0.0
    else:
        payback = float("inf")

    contribution_u = fin["contribution_unit"]
    if contribution_u > 0:
        break_even = fin["fixed_daily"] / contribution_u
    else:
        break_even = float("inf")

    if orders > 0 and math.isfinite(break_even):
        margin_of_safety = (orders - break_even) / orders
    else:
        margin_of_safety = -1.0

    gross_margin = fin["gross_profit_daily"] / fin["daily_revenue"] if fin["daily_revenue"] > 0 else 0.0
    net_margin = monthly_net / fin["monthly_revenue"] if fin["monthly_revenue"] > 0 else 0.0
    price = fin["price"]
    contribution_ratio = contribution_u / price if price > 0 else 0.0

    weights = {name: max(0.0, float(ratio)) for name, ratio in project.categories.items()}
    total_weight = sum(weights.values()) or 1.0
    category_contribution = {
        name: contribution_u * weight / total_weight for name, weight in weights.items()
    }

    days = fin["days"]
    cost_structure = {
        "fixed_monthly": {
            "rent": float(project.monthly_rent),
            "labor": float(project.monthly_labor_cost),
            "marketing": float(project.monthly_marketing_cost),
            "equipment_depreciation": fin["depreciation_monthly"],
        },
        "variable_monthly": {
            "ingredients": fin["daily_ingredient"] * days,
            "packaging": fin["daily_packaging"] * days,
            "commission": fin["daily_commission"] * days,
            "platform_fee": fin["daily_platform"] * days,
        },
        "variable_per_order": {
            "ingredients": fin["ingredient_unit"],
            "packaging": fin["packaging_unit"],
            "commission": fin["commission_unit"],
            "platform_fee": fin["platform_unit"],
        },
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "list_price": float(project.avg_item_price),
        "daily_revenue": fin["daily_revenue"],
        "monthly_revenue": fin["monthly_revenue"],
        "gross_profit_daily": fin["gross_profit_daily"],
        "gross_profit_margin": gross_margin,
        "net_profit": monthly_net,
        "daily_net_profit": fin["daily_profit"],
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "variable_cost_per_order": fin["variable_unit"],
        "contribution_per_order": contribution_u,
        "contribution_margin_ratio": contribution_ratio,
        "category_unit_contribution": category_contribution,
        "fixed_monthly_cost": fin["fixed_monthly"],
        "fixed_daily_cost": fin["fixed_daily"],
        "break_even_daily_orders": break_even,
        "margin_of_safety": margin_of_safety,
        "cost_structure": cost_structure,
        "tier_info": {
            "ingredient_discount": fin["ingredient_discount"],
            "platform_rebate": fin["platform_rebate"],
        },
        "scenario": {
            "subsidy_rate": settings.subsidy_rate,
            "price_elasticity": settings.price_elasticity,
            "category_influence": settings.category_influence,
        },
        "prediction_details": dict(prediction_results),
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and generate suggestions.

    Each factor is increased by SENSITIVITY_STEP (10%). The impact is the
    relative change in monthly net profit versus the base case.
    """
    base_profit = float(analysis_results["net_profit"])
    ranking: List[Tuple[str, float]] = []

    for label, attributes in SENSITIVITY_FACTORS:
        changes = {attr: float(getattr(project, attr)) * (1.0 + SENSITIVITY_STEP) for attr in attributes}
        changed = replace(project, **changes)
        orders = float(predict_daily_orders(changed)["predicted_daily_orders"])
        profit = estimate_monthly_net_profit(changed, orders)
        if abs(base_profit) > 1e-9:
            impact = (profit - base_profit) / abs(base_profit)
        else:
            impact = profit - base_profit
        ranking.append((label, round(float(impact), 4)))

    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions: List[str] = []
    net = float(analysis_results["net_profit"])
    payback = float(analysis_results["payback_period_months"])
    orders = float(analysis_results["predicted_daily_orders"])
    break_even = float(analysis_results["break_even_daily_orders"])
    monthly_revenue = float(analysis_results.get("monthly_revenue", 0.0))

    if net <= 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f}); the store is loss-making under current "
            "assumptions. Review pricing, traffic and the cost base before investing."
        )
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target; "
            "reduce the initial investment or fixed costs."
        )

    if math.isfinite(break_even):
        if orders < break_even:
            suggestions.append(
                f"Predicted volume ({orders:.1f} orders/day) is below break-even ({break_even:.1f} orders/day); "
                "traffic or conversion must improve."
            )
        else:
            suggestions.append(
                f"Safety margin above break-even is {analysis_results['margin_of_safety']:.1%}; "
                "monitor daily orders to protect this buffer."
            )

    gross_margin = float(analysis_results["gross_profit_margin"])
    if gross_margin < GROSS_MARGIN_TARGET:
        suggestions.append(
            f"Gross profit margin ({gross_margin:.1%}) is below the {GROSS_MARGIN_TARGET:.0%} target; "
            "consider tighter ingredient purchasing or menu pricing."
        )
    if float(project.ingredient_cost_ratio) > INGREDIENT_RATIO_LIMIT:
        suggestions.append(
            f"Ingredient cost ratio ({project.ingredient_cost_ratio:.1%}) exceeds the industry benchmark "
            f"of {INGREDIENT_RATIO_LIMIT:.0%}; negotiate bulk purchasing or reduce waste."
        )
    if monthly_revenue > 0:
        rent_share = float(project.monthly_rent) / monthly_revenue
        labor_share = float(project.monthly_labor_cost) / monthly_revenue
        if rent_share > RENT_SHARE_LIMIT:
            suggestions.append(f"Rent takes {rent_share:.1%} of revenue (limit {RENT_SHARE_LIMIT:.0%}); renegotiate the lease.")
        if labor_share > LABOR_SHARE_LIMIT:
            suggestions.append(f"Labor takes {labor_share:.1%} of revenue (limit {LABOR_SHARE_LIMIT:.0%}); optimise staffing rosters.")
    if float(project.conversion_rate) < CONVERSION_RATE_FLOOR:
        suggestions.append(
            f"Order conversion rate ({project.conversion_rate:.1%}) is below {CONVERSION_RATE_FLOOR:.0%}; "
            "invest in product presentation and platform visibility."
        )
    if ranking and abs(ranking[0][1]) > 0:
        suggestions.append(
            f"Most sensitive driver: {ranking[0][0]} (a 10% change moves monthly net profit by "
            f"{ranking[0][1]:+.1%}). Prioritise managing it."
        )
    if not suggestions:
        suggestions.append("Key economics are within benchmark ranges; the project is feasible to proceed.")

    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
