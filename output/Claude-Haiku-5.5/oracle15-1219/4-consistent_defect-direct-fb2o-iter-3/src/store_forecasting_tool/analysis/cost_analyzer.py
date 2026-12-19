"""Cost structure, profitability, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace

from ..core.constants import (
    BENCHMARKS,
    DAYS_PER_MONTH,
    DELIVERY_REBATE_ORDERS,
    DELIVERY_REBATE_RATE,
    DEPRECIATION_MONTHS,
    GROSS_MARGIN_BENCHMARK,
    INGREDIENT_TIER_DISCOUNT,
    INGREDIENT_TIER_ORDERS,
    LABOR_RATIO_BENCHMARK,
    MARGIN_SAFETY_TARGET,
    NEVER_PAYBACK_MONTHS,
    RENT_RATIO_BENCHMARK,
    VARIABLE_FEE_BENCHMARK,
)
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

SENSITIVITY_FACTORS = (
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
    "price_elasticity",
    "category_influence",
)
SENSITIVITY_SHOCK = 0.10


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def compute_unit_economics(project: Project, daily_orders: float) -> dict:
    """Monthly economics at a given average daily order volume.

    Fixed costs: rent, core labour, marketing, equipment depreciation.
    Variable costs: ingredients, packaging, platform commission, platform fee.
    Tiers: bulk ingredient discount and delivery subsidy rebate at volume thresholds.
    Monetary values are in the store's currency per month.
    """
    price = project.avg_item_price * (1 - project.subsidy_rate)
    monthly_orders = max(0.0, float(daily_orders)) * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_ratio = project.ingredient_cost_ratio
    if monthly_orders >= INGREDIENT_TIER_ORDERS:
        ingredient_ratio *= 1 - INGREDIENT_TIER_DISCOUNT
    variable_ratio = (
        ingredient_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    variable_costs = {
        "ingredients": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * project.packaging_cost_ratio,
        "commission": monthly_revenue * project.commission_rate,
        "platform_fee": monthly_revenue * project.platform_fee_rate,
    }
    total_variable = sum(variable_costs.values())

    rebate = monthly_revenue * DELIVERY_REBATE_RATE if monthly_orders >= DELIVERY_REBATE_ORDERS else 0.0
    gross_profit = monthly_revenue - total_variable + rebate

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    total_fixed = sum(fixed_costs.values())

    net_profit = gross_profit - total_fixed
    cash_net_profit = net_profit + depreciation

    return {
        "effective_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "effective_ingredient_ratio": ingredient_ratio,
        "ingredient_tier_applied": monthly_orders >= INGREDIENT_TIER_ORDERS,
        "variable_cost_ratio": variable_ratio,
        "variable_costs": variable_costs,
        "total_variable_costs": total_variable,
        "platform_delivery_rebate": rebate,
        "gross_profit": gross_profit,
        "gross_profit_margin": _safe_div(gross_profit, monthly_revenue),
        "fixed_costs": fixed_costs,
        "total_fixed_costs": total_fixed,
        "net_profit": net_profit,
        "cash_net_profit": cash_net_profit,
        "contribution_per_order": price * (1 - variable_ratio),
        "contribution_margin_ratio": 1 - variable_ratio,
    }


def monthly_net_profit(project: Project, daily_orders: float) -> float:
    """Monthly net profit at the given average daily order volume."""
    return compute_unit_economics(project, daily_orders)["net_profit"]


def break_even_daily_orders(project: Project) -> float:
    """Smallest average daily order volume with non-negative monthly net profit.

    Returns float('inf') if break-even is not reachable at any realistic volume.
    """
    if monthly_net_profit(project, 0.0) >= 0:
        return 0.0
    high = 10.0
    while monthly_net_profit(project, high) < 0:
        high *= 2
        if high > 1e6:
            return float("inf")
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2
        if monthly_net_profit(project, mid) < 0:
            low = mid
        else:
            high = mid
    return high


def payback_months(initial_investment: float, cash_net_profit: float) -> float:
    """Payback period in months; NEVER_PAYBACK_MONTHS if the store never pays back."""
    if initial_investment <= 0:
        return 0.0
    if cash_net_profit <= 0:
        return NEVER_PAYBACK_MONTHS
    return min(initial_investment / cash_net_profit, NEVER_PAYBACK_MONTHS)


def format_payback(months: float) -> str:
    """Human-readable payback period."""
    if months >= NEVER_PAYBACK_MONTHS:
        return "Not paid back within the horizon"
    return f"{months:.1f} months"


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs, cost structure, contribution by category and break-even values."""
    daily = float(prediction_results["predicted_daily_orders"])
    econ = compute_unit_economics(project, daily)
    price = econ["effective_price"]
    revenue = econ["monthly_revenue"]

    break_even = break_even_daily_orders(project)
    finite_break_even = math.isfinite(break_even)
    margin_of_safety = (daily - break_even) / daily if finite_break_even and daily > 0 else 0.0
    break_even_revenue = break_even * DAYS_PER_MONTH * price if finite_break_even else float("inf")

    category_contribution = {}
    for category, ratio in project.categories.items():
        category_contribution[category] = {
            "share": ratio,
            "unit_contribution": econ["contribution_per_order"],
            "monthly_contribution": revenue * econ["contribution_margin_ratio"] * ratio,
        }

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": payback_months(project.initial_investment, econ["cash_net_profit"]),
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": revenue,
        "monthly_gross_profit": econ["gross_profit"],
        "monthly_variable_costs": econ["total_variable_costs"],
        "monthly_fixed_costs": econ["total_fixed_costs"],
        "variable_cost_breakdown": econ["variable_costs"],
        "fixed_cost_breakdown": econ["fixed_costs"],
        "platform_delivery_rebate": econ["platform_delivery_rebate"],
        "ingredient_tier_applied": econ["ingredient_tier_applied"],
        "contribution_per_order": econ["contribution_per_order"],
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "cash_net_profit": econ["cash_net_profit"],
        "break_even_daily_orders": break_even,
        "break_even_monthly_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "rent_to_revenue": _safe_div(project.monthly_rent, revenue),
        "labor_to_revenue": _safe_div(project.monthly_labor_cost, revenue),
        "category_contribution": category_contribution,
    }


def _profit_for_project(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return monthly_net_profit(project, prediction["predicted_daily_orders"])


def _build_suggestions(project: Project, results: dict, ranking: list) -> list[str]:
    candidates: list[str] = []
    margin = results["gross_profit_margin"]
    if margin < GROSS_MARGIN_BENCHMARK:
        candidates.append(
            f"Gross profit margin is {margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark: "
            "review ingredient purchasing tiers and portion control."
        )

    ingredient_high = BENCHMARKS["ingredient_cost_ratio"][1]
    if project.ingredient_cost_ratio > ingredient_high:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} (benchmark up to "
            f"{ingredient_high:.0%}): negotiate bulk purchasing to reach the "
            f"{INGREDIENT_TIER_ORDERS}-order discount tier."
        )

    if results["rent_to_revenue"] > RENT_RATIO_BENCHMARK:
        candidates.append(
            f"Rent takes {results['rent_to_revenue']:.1%} of revenue (benchmark "
            f"{RENT_RATIO_BENCHMARK:.0%}): renegotiate the lease or review location economics."
        )

    if results["labor_to_revenue"] > LABOR_RATIO_BENCHMARK:
        candidates.append(
            f"Core labour takes {results['labor_to_revenue']:.1%} of revenue (benchmark "
            f"{LABOR_RATIO_BENCHMARK:.0%}): align shift scheduling with the weekday and weekend curves."
        )

    fee_ratio = project.commission_rate + project.platform_fee_rate
    if fee_ratio > VARIABLE_FEE_BENCHMARK:
        candidates.append(
            f"Platform commission and fees total {fee_ratio:.1%} of revenue: shift part of the "
            "volume to direct ordering channels."
        )

    conversion_low, conversion_high, _ = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < conversion_low:
        candidates.append(
            f"In-store conversion rate is {project.conversion_rate:.1%}, below the "
            f"{conversion_low:.0%}-{conversion_high:.0%} benchmark: improve menu display and "
            "in-store promotions."
        )

    if results["margin_of_safety"] < MARGIN_SAFETY_TARGET:
        candidates.append(
            f"Margin of safety is {results['margin_of_safety']:.1%} (target "
            f"{MARGIN_SAFETY_TARGET:.0%}): protect volume during low-traffic periods."
        )

    if ranking:
        top_name = ranking[0][0]
        candidates.append(
            f"The most sensitive profit driver is '{top_name}': monitor it closely and "
            "build contingency plans around it."
        )

    fallback = [
        "Use the weekday, weekend and holiday order curves to align staffing with demand peaks.",
        "Test platform subsidy rates to balance customer price sensitivity against subsidy cost.",
        "Shift the category mix toward higher-contribution items to lift the contribution margin.",
        "Review the cost structure monthly and compare it against the break-even order volume.",
    ]

    selected = candidates[:5]
    for item in fallback:
        if len(selected) >= 3:
            break
        if item not in selected:
            selected.append(item)
    return selected[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by impact and generate improvement suggestions.

    Each factor is moved by -10% and +10%; the swing in monthly net profit
    (absolute difference between the two outcomes) is the impact measure.
    Demand-side factors are re-run through the forecasting engine.
    """
    ranking: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = getattr(project, factor)
        low_project = replace(project, **{factor: base_value * (1 - SENSITIVITY_SHOCK)})
        high_project = replace(project, **{factor: base_value * (1 + SENSITIVITY_SHOCK)})
        swing = abs(_profit_for_project(high_project) - _profit_for_project(low_project))
        ranking.append((factor, float(swing)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
