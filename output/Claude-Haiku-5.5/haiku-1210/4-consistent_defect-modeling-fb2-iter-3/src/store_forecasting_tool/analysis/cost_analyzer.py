"""Cost structure analysis, contribution margin, break-even, payback and sensitivity analysis."""
from __future__ import annotations

import dataclasses
import math
from typing import Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
TARGET_PAYBACK_MONTHS = 36
SENSITIVITY_DELTA = 0.10
SUGGESTION_MIN = 3
SUGGESTION_MAX = 5
KEY_FACTOR_COUNT = 5
INF = float("inf")

# Fixed order in which parameters are entered; used for key-factor listing.
PARAMETER_ORDER: Tuple[str, ...] = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "category_influence_factor",
    "subsidy_rate",
    "price_elasticity",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)

VARIABLE_COST_ITEMS = ("ingredient", "packaging", "commission", "platform_fee")
FIXED_COST_ITEMS = ("rent", "labor", "marketing", "depreciation")


def _as_float(value, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number):
        return default
    return number


def _discount_for(rules, cost_item: str, monthly_orders: float) -> float:
    rates = [
        r.discount_rate
        for r in rules
        if getattr(r, "cost_item", "") == cost_item and monthly_orders >= r.threshold_volume
    ]
    return max(rates) if rates else 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly cost structure, profit KPIs, break-even and payback."""
    daily_orders = _as_float(prediction_results.get("predicted_daily_orders"), 0.0)
    price = _as_float(prediction_results.get("customer_unit_price"), float(project.avg_item_price))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _discount_for(project.tiered_rules, "ingredient", monthly_orders)
    platform_discount = _discount_for(project.tiered_rules, "platform_fee", monthly_orders)

    ingredient = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform_fee = revenue * project.platform_fee_rate * (1.0 - platform_discount)
    variable_total = ingredient + packaging + commission + platform_fee

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_total = rent + labor + marketing + depreciation

    cost_breakdown = {
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform_fee,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
    }

    gross_profit = revenue - ingredient - packaging
    gross_profit_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total

    variable_per_order = variable_total / monthly_orders if monthly_orders > 0 else 0.0
    unit_contribution = price - variable_per_order

    if unit_contribution > 0:
        break_even_monthly_orders = fixed_total / unit_contribution
        break_even_daily_orders = break_even_monthly_orders / DAYS_PER_MONTH
        break_even_revenue = break_even_monthly_orders * price
    else:
        break_even_monthly_orders = INF
        break_even_daily_orders = INF
        break_even_revenue = INF

    investment = float(project.initial_investment)
    if investment <= 0:
        payback_months = 0.0
    elif net_profit > 0:
        payback_months = investment / net_profit
    else:
        payback_months = INF

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "variable_cost_per_order": variable_per_order,
        "unit_contribution": unit_contribution,
        "cost_breakdown": cost_breakdown,
        "break_even_monthly_orders": break_even_monthly_orders,
        "break_even_daily_orders": break_even_daily_orders,
        "break_even_revenue": break_even_revenue,
        "ingredient_discount": ingredient_discount,
        "platform_fee_discount": platform_discount,
        "exposure_rate": _as_float(prediction_results.get("exposure_rate"), 0.0),
        "in_store_conversion_rate": _as_float(prediction_results.get("in_store_conversion_rate"), 0.0),
        "order_conversion_rate": _as_float(prediction_results.get("order_conversion_rate"), 0.0),
        "category_match_factor": _as_float(prediction_results.get("category_match_factor"), 0.0),
        "fluctuation_factors": dict(prediction_results.get("fluctuation_factors", {})),
        "time_period_volumes": dict(prediction_results.get("time_period_volumes", {})),
    }


def run_full_analysis(project: Project) -> dict:
    """Run the forecasting engine and the cost analysis for a project."""
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def _parameter_impact(project: Project, name: str, base_profit: float) -> float:
    """Largest absolute change in monthly net profit for a +/-10% change of one parameter."""
    value = float(getattr(project, name))
    deltas: List[float] = []
    for factor in (1.0 + SENSITIVITY_DELTA, 1.0 - SENSITIVITY_DELTA):
        try:
            variant = dataclasses.replace(project, **{name: value * factor})
        except (ValueError, TypeError):
            continue
        deltas.append(abs(run_full_analysis(variant)["net_profit"] - base_profit))
    return max(deltas, default=0.0)


def _fmt_number(value: float) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:,.1f}"


def _build_suggestions(project: Project, res: dict) -> List[str]:
    candidates: List[str] = []
    revenue = _as_float(res.get("monthly_revenue"), 0.0)
    breakdown = res.get("cost_breakdown", {})
    net = _as_float(res.get("net_profit"), 0.0)
    payback = _as_float(res.get("payback_period_months"), INF)
    break_even = _as_float(res.get("break_even_daily_orders"), INF)
    daily = _as_float(res.get("predicted_daily_orders"), 0.0)
    gpm = _as_float(res.get("gross_profit_margin"), 0.0)
    category_match = _as_float(res.get("category_match_factor"), 1.0)

    if net <= 0:
        candidates.append(
            f"[Profitability] Monthly net profit is {net:,.0f}. Reduce fixed costs (rent, labor, marketing) "
            f"or raise daily orders above the break-even level of {_fmt_number(break_even)} orders/day."
        )
    elif not math.isfinite(payback) or payback > TARGET_PAYBACK_MONTHS:
        candidates.append(
            f"[Investment] Payback period is {'not reachable' if not math.isfinite(payback) else f'{payback:.1f} months'}, "
            f"above the {TARGET_PAYBACK_MONTHS}-month target. Reduce initial investment or fixed operating costs."
        )
    if math.isfinite(break_even) and daily < break_even:
        candidates.append(
            f"[Volume] Predicted {daily:.1f} orders/day fall short of break-even ({break_even:.1f}/day). "
            f"Improve exposure through delivery-platform ranking and local promotions."
        )
    if project.ingredient_cost_ratio > 0.35:
        candidates.append(
            f"[Ingredients] Ingredient cost ratio is {project.ingredient_cost_ratio:.0%}, above the 35% ceiling. "
            f"Negotiate bulk purchasing and reach the volume tiers that unlock ingredient discounts."
        )
    if revenue > 0:
        rent_share = _as_float(breakdown.get("rent"), 0.0) / revenue
        labor_share = _as_float(breakdown.get("labor"), 0.0) / revenue
        marketing_share = _as_float(breakdown.get("marketing"), 0.0) / revenue
        if rent_share > 0.12:
            candidates.append(
                f"[Rent] Rent absorbs {rent_share:.0%} of revenue (benchmark 12% or less). "
                f"Consider renegotiating the lease or a smaller footprint."
            )
        if labor_share > 0.25:
            candidates.append(
                f"[Labor] Labor cost is {labor_share:.0%} of revenue (benchmark 25% or less). "
                f"Adjust staffing to the weekday, weekend and holiday demand curve."
            )
        if marketing_share > 0.08:
            candidates.append(
                f"[Marketing] Marketing spend is {marketing_share:.0%} of revenue (benchmark 8% or less). "
                f"Shift spend toward channels with the best order conversion."
            )
    if gpm < 0.55:
        candidates.append(
            f"[Margin] Gross profit margin is {gpm:.0%}. Review recipe costing and pricing of low-margin products."
        )
    if category_match < 0.8:
        candidates.append(
            f"[Category] Category structure is concentrated (match factor {category_match:.2f}). "
            f"Diversify the category mix to lift in-store conversion."
        )
    if project.subsidy_rate > 0.10:
        candidates.append(
            f"[Subsidy] Platform subsidy rate is {project.subsidy_rate:.0%}, which erodes unit revenue. "
            f"Limit subsidy-funded promotions to peak periods."
        )

    fillers = [
        "[Menu] Optimize the menu mix toward high contribution-margin products.",
        "[Conversion] Improve in-store conversion through merchandising and peak-hour promotions.",
        "[Platforms] Review commission and platform fee terms with delivery platforms.",
        "[Operations] Track weekday, weekend and holiday fluctuation to schedule inventory and staff.",
    ]

    suggestions = candidates[:SUGGESTION_MAX]
    for filler in fillers:
        if len(suggestions) >= SUGGESTION_MIN:
            break
        suggestions.append(filler)
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank parameters by impact on monthly net profit and generate improvement suggestions.

    Returns:
        "sensitivity_analysis": list of (factor name, impact) sorted by impact, descending.
        "key_factors": list of (factor name, impact) for the top factors, in PARAMETER_ORDER.
        "suggestions": list of 3-5 improvement suggestions.
    """
    base_results = run_full_analysis(project)
    base_profit = base_results["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for name in PARAMETER_ORDER:
        impacts.append((name, _parameter_impact(project, name, base_profit)))
    ranking = sorted(impacts, key=lambda item: (-item[1], PARAMETER_ORDER.index(item[0])))

    top_names = {name for name, _ in ranking[:KEY_FACTOR_COUNT]}
    key_factors = [(name, impact) for name, impact in impacts if name in top_names]

    merged = dict(base_results)
    merged.update(analysis_results or {})
    suggestions = _build_suggestions(project, merged)

    return {
        "sensitivity_analysis": ranking,
        "key_factors": key_factors,
        "suggestions": suggestions,
    }
