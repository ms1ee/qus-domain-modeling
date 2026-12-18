"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import (
    DEPRECIATION_MONTHS,
    OPERATING_DAYS_PER_MONTH,
    Project,
)
from .prediction_engine import effective_price, predict_daily_orders
from .time_series import build_weekly_profile

# Tiered cost structure: (monthly revenue threshold, ingredient cost multiplier)
BULK_PURCHASE_TIERS: Tuple[Tuple[float, float], ...] = (
    (300000.0, 0.93),
    (150000.0, 0.96),
)
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 9000.0  # monthly orders
DELIVERY_SUBSIDY_MULTIPLIER = 0.90         # platform fee multiplier once threshold is met

SENSITIVITY_SHIFT = 0.10
SENSITIVITY_FACTORS: Tuple[str, ...] = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)


def _bulk_multiplier(monthly_revenue: float) -> float:
    for threshold, multiplier in BULK_PURCHASE_TIERS:
        if monthly_revenue >= threshold:
            return multiplier
    return 1.0


def _build_structure(project: Project, daily_orders: float, price: float) -> Dict[str, object]:
    days = OPERATING_DAYS_PER_MONTH
    monthly_orders = daily_orders * days
    monthly_revenue = monthly_orders * price

    bulk_multiplier = _bulk_multiplier(monthly_revenue)
    ingredient_ratio = project.ingredient_cost_ratio * bulk_multiplier
    delivery_subsidy_applied = monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD
    platform_ratio = project.platform_fee_rate
    if delivery_subsidy_applied:
        platform_ratio *= DELIVERY_SUBSIDY_MULTIPLIER
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate

    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio
    variable_breakdown = {
        "ingredients": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
    }
    variable_costs = sum(variable_breakdown.values())

    fixed_breakdown = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    fixed_costs = sum(fixed_breakdown.values())

    contribution_ratio = 1.0 - variable_ratio
    contribution_per_order = price * contribution_ratio
    if contribution_per_order > 0:
        break_even_daily = fixed_costs / (contribution_per_order * days)
        break_even_monthly_revenue = fixed_costs / contribution_ratio
    else:
        break_even_daily = math.inf
        break_even_monthly_revenue = math.inf

    return {
        "operating_days": days,
        "daily_orders": daily_orders,
        "unit_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "bulk_purchase_multiplier": bulk_multiplier,
        "delivery_subsidy_applied": delivery_subsidy_applied,
        "ingredient_cost_ratio_effective": ingredient_ratio,
        "platform_fee_rate_effective": platform_ratio,
        "variable_cost_ratio": variable_ratio,
        "variable_cost_breakdown": variable_breakdown,
        "variable_costs": variable_costs,
        "fixed_cost_breakdown": fixed_breakdown,
        "fixed_costs": fixed_costs,
        "contribution_margin_ratio": contribution_ratio,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_monthly_revenue,
    }


def get_cost_structure(project: Project, analysis_results: dict) -> Dict[str, object]:
    """Return the detailed cost structure for the forecast embedded in analysis_results."""
    daily_orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results.get("avg_item_price", effective_price(project)))
    return _build_structure(project, daily_orders, price)


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute revenue, margins, net profit, payback period and break-even indicators."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("effective_price", effective_price(project)))
    structure = _build_structure(project, daily_orders, price)

    revenue = float(structure["monthly_revenue"])
    variable_breakdown = structure["variable_cost_breakdown"]
    variable_costs = float(structure["variable_costs"])
    fixed_costs = float(structure["fixed_costs"])

    gross_profit = revenue - variable_breakdown["ingredients"] - variable_breakdown["packaging"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_costs - fixed_costs

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    contribution_ratio = float(structure["contribution_margin_ratio"])
    contribution_per_order = float(structure["contribution_per_order"])
    unit_contribution = {
        category: price * share * contribution_ratio
        for category, share in project.categories.items()
    }

    weekly_profile = prediction_results.get("weekly_profile") or build_weekly_profile(daily_orders)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "monthly_revenue": revenue,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "variable_cost_breakdown": dict(variable_breakdown),
        "fixed_cost_breakdown": dict(structure["fixed_cost_breakdown"]),
        "bulk_purchase_multiplier": float(structure["bulk_purchase_multiplier"]),
        "delivery_subsidy_applied": bool(structure["delivery_subsidy_applied"]),
        "ingredient_cost_ratio_effective": float(structure["ingredient_cost_ratio_effective"]),
        "platform_fee_rate_effective": float(structure["platform_fee_rate_effective"]),
        "contribution_margin_ratio": contribution_ratio,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": float(structure["break_even_daily_orders"]),
        "break_even_monthly_revenue": float(structure["break_even_monthly_revenue"]),
        "unit_contribution_by_category": unit_contribution,
        "weekly_profile": weekly_profile,
    }


def _evaluate_net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _generate_suggestions(project: Project, analysis: dict, structure: dict) -> List[str]:
    candidates: List[str] = []
    revenue = float(structure["monthly_revenue"])
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        channel_ratio = project.commission_rate + float(structure["platform_fee_rate_effective"])
        if rent_ratio > 0.12:
            candidates.append(
                f"Rent is {rent_ratio:.1%} of revenue (benchmark <= 12%): renegotiate the lease "
                "or review the store footprint."
            )
        if labor_ratio > 0.25:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark <= 25%): align shift "
                "schedules with the forecast weekday/weekend curve."
            )
        if channel_ratio > 0.20:
            candidates.append(
                f"Delivery channel fees take {channel_ratio:.1%} of revenue: negotiate commission "
                "rates or grow direct ordering."
            )
    if project.ingredient_cost_ratio > 0.35:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} (benchmark <= 35%): "
            "tighten portion control and consolidate bulk purchasing."
        )
    if project.conversion_rate < 0.25:
        candidates.append(
            f"In-store conversion is {project.conversion_rate:.1%} (below 25%): improve menu "
            "merchandising and staff upselling."
        )
    if project.subsidy_rate > 0.08:
        candidates.append(
            f"Platform subsidy of {project.subsidy_rate:.1%} erodes unit price: cap the subsidy "
            "or target it at off-peak hours."
        )
    if project.categories:
        top_share = max(project.categories.values())
        if top_share > 0.60:
            candidates.append(
                f"One category holds {top_share:.0%} of the mix: diversify the menu to reduce "
                "dependence on a single category."
            )
    payback = float(analysis.get("payback_period_months", math.inf))
    if not math.isfinite(payback) or payback > 24:
        candidates.append(
            "Payback exceeds 24 months (or never occurs): reduce initial investment or fixed costs."
        )

    fallbacks = [
        "Compare actual daily orders with the forecast every week and recalibrate the conversion rate.",
        "Shift staffing toward the weekend and holiday peaks shown in the weekly volume profile.",
        "Run targeted promotions on weekdays where the forecast volume is lowest.",
    ]
    selected = candidates[:5]
    for suggestion in fallbacks:
        if len(selected) >= 3:
            break
        selected.append(suggestion)
    return selected


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank parameters by their impact on monthly net profit and generate suggestions.

    sensitivity_analysis: list of (factor name, impact) sorted by impact descending, where
    impact is the absolute change of monthly net profit when the factor rises by 10%.
    """
    base_net = _evaluate_net_profit(project)
    impacts: List[Tuple[str, float]] = []
    for field_name in SENSITIVITY_FACTORS:
        value = float(getattr(project, field_name))
        if value == 0:
            impacts.append((field_name, 0.0))
            continue
        shifted = replace(project, **{field_name: value * (1.0 + SENSITIVITY_SHIFT)})
        impacts.append((field_name, abs(_evaluate_net_profit(shifted) - base_net)))

    ranking = sorted(impacts, key=lambda item: item[1], reverse=True)
    ranking_rounded = [(name, round(value, 2)) for name, value in ranking]

    merged = dict(analysis_results)
    if "predicted_daily_orders" not in merged:
        prediction = predict_daily_orders(project)
        merged = analyze_costs_and_profits(project, prediction)
    structure = get_cost_structure(project, merged)
    suggestions = _generate_suggestions(project, merged, structure)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking_rounded,
    }
