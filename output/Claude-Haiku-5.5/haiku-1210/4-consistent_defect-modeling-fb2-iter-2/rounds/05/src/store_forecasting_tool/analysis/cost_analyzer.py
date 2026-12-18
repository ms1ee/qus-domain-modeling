"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Dict, List, Tuple

from ..core.project_models import DEFAULT_PLATFORM_SUBSIDY_RATE
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# Tiered cost rules: (monthly order threshold, discount rate).
BULK_PURCHASE_TIERS = ((3000, 0.03), (6000, 0.06))       # ingredient discount
DELIVERY_SUBSIDY_TIERS = ((5000, 0.01), (10000, 0.02))   # platform fee reduction

TIERED_COST_RULE_DESCRIPTIONS = (
    "Bulk purchasing: ingredient cost reduced by 3% at 3,000 monthly orders and 6% at 6,000.",
    "Delivery subsidy: platform fee reduced by 1 point at 5,000 monthly orders and 2 points at 10,000.",
)

# Parameters in fixed entry order (used for sensitivity analysis).
SENSITIVITY_PARAMETERS = (
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
    "commission_rate", "platform_fee_rate", "platform_subsidy_rate", "price_elasticity",
    "category_influence_factor",
)
SENSITIVITY_STEP = 0.10
SCENARIO_MULTIPLIERS = (0.5, 0.75, 1.0, 1.25, 1.5)


def _tier_rate(monthly_orders: float, tiers) -> float:
    rate = 0.0
    for threshold, value in tiers:
        if monthly_orders >= threshold:
            rate = value
    return rate


def _subsidy(project) -> float:
    return float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))


def customer_unit_price(project) -> float:
    """Customer unit price after platform subsidy."""
    return float(project.avg_item_price) * (1.0 - _subsidy(project))


def _financials(project, unit_price: float, daily_orders: float) -> dict:
    daily_orders = max(0.0, float(daily_orders))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    ingredient_discount = _tier_rate(monthly_orders, BULK_PURCHASE_TIERS)
    platform_discount = _tier_rate(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_ratio = max(0.0, project.platform_fee_rate - platform_discount)

    unit_cogs = unit_price * (ingredient_ratio + project.packaging_cost_ratio)
    unit_selling = unit_price * (project.commission_rate + platform_ratio)
    unit_contribution = unit_price - unit_cogs - unit_selling

    monthly_revenue = unit_price * monthly_orders
    monthly_gross_profit = monthly_revenue - unit_cogs * monthly_orders

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed_costs.values())
    net_profit = unit_contribution * monthly_orders - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "ingredient_discount": ingredient_discount,
        "platform_discount": platform_discount,
        "unit_contribution": unit_contribution,
        "variable_cost_per_order": unit_price - unit_contribution,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "fixed_costs": fixed_costs,
        "monthly_fixed_costs": fixed_total,
        "net_profit": net_profit,
    }


def profit_at_volume(project, daily_orders: float, unit_price: float = None) -> float:
    """Monthly net profit for a given average daily order volume."""
    if unit_price is None:
        unit_price = customer_unit_price(project)
    return _financials(project, float(unit_price), float(daily_orders))["net_profit"]


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Cost structure, profitability, payback and break-even analysis."""
    predicted = float(prediction_results.get("predicted_daily_orders", 0.0))
    unit_price = float(prediction_results.get("customer_unit_price", customer_unit_price(project)))
    fin = _financials(project, unit_price, predicted)

    revenue = fin["monthly_revenue"]
    gross_margin = fin["monthly_gross_profit"] / revenue if revenue > 0 else 0.0
    net_profit = fin["net_profit"]

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = float("inf")

    unit_contribution = fin["unit_contribution"]
    cmr = unit_contribution / unit_price if unit_price > 0 else 0.0
    fixed_total = fin["monthly_fixed_costs"]
    # Break-even at the volume tier implied by the current forecast.
    if unit_contribution > 0:
        break_even = fixed_total / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even = float("inf")

    scenarios: List[Tuple[float, float]] = []
    for multiplier in SCENARIO_MULTIPLIERS:
        orders = predicted * multiplier
        scenarios.append((orders, _financials(project, unit_price, orders)["net_profit"]))

    total_share = sum(v for v in project.categories.values() if v > 0)
    category_contributions = {}
    for name, value in project.categories.items():
        share = value / total_share if total_share > 0 else 0.0
        category_contributions[name] = {"share": share, "unit_contribution": unit_contribution}

    return {
        "predicted_daily_orders": predicted,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": unit_price,
        "platform_subsidy_rate": _subsidy(project),
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": cmr,
        "variable_cost_per_order": fin["variable_cost_per_order"],
        "monthly_revenue": revenue,
        "monthly_gross_profit": fin["monthly_gross_profit"],
        "gross_profit_margin": gross_margin,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fin["fixed_costs"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
        "break_even_scenarios": scenarios,
        "tier_discounts": {
            "ingredient": fin["ingredient_discount"],
            "platform_fee": fin["platform_discount"],
        },
        "category_contributions": category_contributions,
        "tiered_cost_rules": list(TIERED_COST_RULE_DESCRIPTIONS),
        "exposure": prediction_results.get("exposure"),
        "location_factor": prediction_results.get("location_factor"),
        "category_match": prediction_results.get("category_match"),
        "in_store_conversion_rate": prediction_results.get("in_store_conversion_rate"),
        "order_conversion_rate": prediction_results.get("order_conversion_rate"),
        "price_elasticity": prediction_results.get("price_elasticity"),
        "category_influence_factor": prediction_results.get("category_influence_factor"),
        "conversion_stages": prediction_results.get("conversion_stages", []),
        "volume_fluctuation": prediction_results.get("volume_fluctuation", {}),
    }


def _perturbed(value: float) -> float:
    if value == 0:
        return SENSITIVITY_STEP
    return value * (1.0 + SENSITIVITY_STEP)


def _net_profit_with(project, name: str, value: float) -> float:
    clone = copy.copy(project)
    setattr(clone, name, value)
    prediction = predict_daily_orders(clone)
    return analyze_costs_and_profits(clone, prediction)["net_profit"]


def _build_suggestions(project, results: dict) -> List[str]:
    candidates: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    subsidy = float(results.get("platform_subsidy_rate", _subsidy(project)))

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        channel_ratio = project.commission_rate + project.platform_fee_rate
        marketing_ratio = project.monthly_marketing_cost / revenue
        if rent_ratio > 0.10:
            candidates.append(f"Rent: rent takes {rent_ratio:.1%} of revenue (benchmark 10% or less); "
                              "renegotiate the lease or reduce floor space.")
        if labor_ratio > 0.30:
            candidates.append(f"Labor: personnel costs take {labor_ratio:.1%} of revenue; "
                              "optimize shift scheduling and cross-train staff.")
        if channel_ratio > 0.25:
            candidates.append(f"Channels: commission and platform fees total {channel_ratio:.1%}; "
                              "grow private-domain traffic and membership sales.")
        if project.ingredient_cost_ratio > 0.35:
            candidates.append(f"Ingredients: cost ratio is {project.ingredient_cost_ratio:.1%}; "
                              "apply menu engineering and pursue bulk purchase agreements.")
        if marketing_ratio > 0.08:
            candidates.append(f"Marketing: spend is {marketing_ratio:.1%} of revenue; "
                              "shift budget toward channels with the best return.")
    if subsidy > 0.08:
        candidates.append(f"Subsidy: platform subsidy of {subsidy:.1%} compresses unit price; "
                          "limit subsidy depth to high-margin items.")

    payback = float(results.get("payback_period_months", float("inf")))
    if not math.isfinite(payback) or payback > 36:
        candidates.append("Investment: payback exceeds 36 months; reduce initial investment "
                          "or raise order volume before opening.")

    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    if predicted > 0 and (not math.isfinite(break_even) or break_even > 0.8 * predicted):
        candidates.append("Traffic: the forecast safety margin over break-even is under 20%; "
                          "invest in exposure and in-store conversion.")

    fallbacks = [
        "Demand peaks: strengthen weekend and holiday promotions to capture the forecast peaks.",
        "Category mix: review category contributions regularly and feature high-share items first.",
        "Monitoring: track daily orders against the break-even line and adjust staffing weekly.",
        "Procurement: consolidate purchasing to reach the next ingredient discount tier.",
    ]
    for item in fallbacks:
        if len(candidates) >= 3:
            break
        candidates.append(item)
    return candidates[:5]


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Impact of a +10% change in each parameter on monthly net profit.

    'sensitivity_analysis' lists (parameter name, absolute profit impact)
    pairs ranked by degree of impact, highest first. 'suggestions' lists
    3-5 operational improvement areas.
    """
    base_prediction = predict_daily_orders(project)
    base_results = analyze_costs_and_profits(project, base_prediction)
    base_profit = base_results["net_profit"]

    sensitivity: List[Tuple[str, float]] = []
    for name in SENSITIVITY_PARAMETERS:
        value = float(getattr(project, name))
        new_profit = _net_profit_with(project, name, _perturbed(value))
        sensitivity.append((name, abs(new_profit - base_profit)))

    # Ranking by degree of impact (stable sort keeps entry order for ties).
    ranked = sorted(sensitivity, key=lambda item: item[1], reverse=True)

    if "monthly_revenue" in analysis_results:
        current = dict(base_results)
        current.update(analysis_results)
    else:
        current = base_results
    suggestions = _build_suggestions(project, current)
    return {"suggestions": suggestions, "sensitivity_analysis": ranked}
