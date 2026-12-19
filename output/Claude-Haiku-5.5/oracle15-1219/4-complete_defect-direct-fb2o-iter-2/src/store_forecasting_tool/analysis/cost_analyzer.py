"""Cost structure, contribution margin, break-even, KPI and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .prediction_engine import effective_unit_price, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 3
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((600.0, 0.08), (300.0, 0.05))
PLATFORM_FEE_TIERS: Tuple[Tuple[float, float], ...] = ((400.0, 0.10),)
PAYBACK_WARNING_MONTHS = 36.0
GROSS_MARGIN_BENCHMARK = 0.55
SENSITIVITY_DELTA = 0.10
SCENARIO_RATIOS = (0.6, 0.8, 1.0, 1.2)
SENSITIVITY_FACTORS = (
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
    "platform_subsidy_rate",
    "category_influence_factor",
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _tier_discount(orders: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, discount in sorted(tiers, key=lambda t: t[0], reverse=True):
        if orders >= threshold:
            return discount
    return 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs, unit contribution, KPIs and break-even for a forecast.

    Monetary KPIs are in CNY; ``net_profit`` is monthly. ``payback_period_months``
    is ``math.inf`` when the investment is never recovered.
    """
    orders = max(float(prediction_results.get("daily_orders", 0.0)), 0.0)
    price = float(prediction_results.get("effective_unit_price", effective_unit_price(project)))
    tier_notes: List[str] = []

    ingredient_discount = _tier_discount(orders, INGREDIENT_BULK_TIERS)
    if ingredient_discount > 0:
        tier_notes.append(
            f"Ingredient bulk-purchase discount of {ingredient_discount:.0%} applied "
            f"at {orders:.1f} orders/day"
        )
    platform_discount = _tier_discount(orders, PLATFORM_FEE_TIERS)
    if platform_discount > 0:
        tier_notes.append(
            f"Delivery subsidy: platform fee reduced by {platform_discount:.0%} "
            f"at {orders:.1f} orders/day"
        )

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_rate = project.platform_fee_rate * (1.0 - platform_discount)

    ingredient_unit = price * ingredient_ratio
    packaging_unit = price * project.packaging_cost_ratio
    commission_unit = price * project.commission_rate
    platform_unit = price * platform_rate
    variable_unit = ingredient_unit + packaging_unit + commission_unit + platform_unit
    unit_contribution = price - variable_unit
    contribution_rate = _safe_div(unit_contribution, price)
    gross_margin = _safe_div(price - ingredient_unit - packaging_unit, price)

    depreciation_monthly = project.initial_investment / (DEPRECIATION_YEARS * 12)
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation_monthly
    )
    daily_fixed = monthly_fixed / DAYS_PER_MONTH

    daily_revenue = orders * price
    daily_variable = orders * variable_unit
    daily_net = daily_revenue - daily_variable - daily_fixed
    monthly_net = daily_net * DAYS_PER_MONTH
    monthly_cash = monthly_net + depreciation_monthly

    if project.initial_investment <= 0:
        payback = 0.0
    elif monthly_cash > 0:
        payback = project.initial_investment / monthly_cash
    else:
        payback = math.inf

    break_even = daily_fixed / unit_contribution if unit_contribution > 0 else math.inf

    categories = project.normalized_categories()
    category_contribution = {
        name: price * ratio - variable_unit * ratio for name, ratio in categories.items()
    }

    return {
        "predicted_daily_orders": float(orders),
        "avg_item_price": float(price),
        "gross_profit_margin": float(gross_margin),
        "net_profit": float(monthly_net),
        "payback_period_months": float(payback),
        "net_profit_basis": "monthly",
        "variable_cost_per_order": float(variable_unit),
        "ingredient_cost_per_order": float(ingredient_unit),
        "packaging_cost_per_order": float(packaging_unit),
        "commission_cost_per_order": float(commission_unit),
        "platform_fee_per_order": float(platform_unit),
        "unit_contribution": float(unit_contribution),
        "contribution_margin_rate": float(contribution_rate),
        "monthly_fixed_cost": float(monthly_fixed),
        "daily_fixed_cost": float(daily_fixed),
        "depreciation_monthly": float(depreciation_monthly),
        "daily_revenue": float(daily_revenue),
        "daily_variable_cost": float(daily_variable),
        "daily_net_profit": float(daily_net),
        "monthly_revenue": float(daily_revenue * DAYS_PER_MONTH),
        "break_even_daily_orders": float(break_even),
        "category_unit_contribution": {k: float(v) for k, v in category_contribution.items()},
        "tier_adjustments": tier_notes,
        "prediction": dict(prediction_results),
    }


def _monthly_net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by the swing in monthly net profit for a +/-10% change.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, swing), ...]}``
    with the sensitivity list sorted from most to least influential.
    """
    sensitivity: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        up_project = replace(project, **{factor: base_value * (1.0 + SENSITIVITY_DELTA)})
        down_project = replace(project, **{factor: base_value * (1.0 - SENSITIVITY_DELTA)})
        swing = abs(_monthly_net_profit(up_project) - _monthly_net_profit(down_project))
        sensitivity.append((factor, float(swing)))
    sensitivity.sort(key=lambda pair: pair[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(project: Project, analysis: dict,
                       sensitivity: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net = float(analysis.get("net_profit", 0.0))
    payback = float(analysis.get("payback_period_months", 0.0))
    margin = float(analysis.get("gross_profit_margin", 0.0))
    orders = float(analysis.get("predicted_daily_orders", 0.0))
    break_even = float(analysis.get("break_even_daily_orders", math.inf))

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f} CNY): reduce fixed costs "
            "or increase order volume."
        )
    if math.isinf(payback):
        suggestions.append(
            "The initial investment is not recovered under current assumptions; "
            "revisit rent, labor and investment levels."
        )
    elif payback > PAYBACK_WARNING_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds {PAYBACK_WARNING_MONTHS:.0f} months; "
            "consider cost optimization or a lower investment."
        )
    if math.isfinite(break_even) and orders < break_even:
        suggestions.append(
            f"Predicted daily orders ({orders:.1f}) are below break-even ({break_even:.1f})."
        )
    if margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin {margin:.1%} is below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark; "
            "review ingredient and packaging costs or pricing."
        )
    low, high = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > high:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} exceeds the "
            f"{high:.0%} benchmark; negotiate bulk purchasing or tighten portioning."
        )
    low, _ = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < low:
        suggestions.append(
            f"Order conversion rate {project.conversion_rate:.0%} is below the {low:.0%} "
            "benchmark; improve menu presentation and promotions."
        )
    if sensitivity:
        top_name, top_swing = sensitivity[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} (monthly profit swing {top_swing:,.0f} CNY "
            f"for a ±{SENSITIVITY_DELTA:.0%} change); prioritize managing it."
        )
    if not suggestions:
        suggestions.append("Store economics look healthy; keep monitoring key drivers.")
    return suggestions
