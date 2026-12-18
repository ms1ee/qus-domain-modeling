"""Cost structure analysis, profitability KPIs, break-even analysis and sensitivity ranking."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Tuple

from ..core.project_models import Project
from ..core.settings import (
    BENCHMARKS,
    COST_TIERS,
    DAYS_PER_MONTH,
    DEPRECIATION_MONTHS,
    PAYBACK_NOT_REACHED_MONTHS,
    SENSITIVITY_SWING,
    UNREACHABLE_VOLUME,
)
from .prediction_engine import predict_daily_orders

# Fixed order in which the key parameters are entered (used for ranking display)
PARAMETER_ORDER = (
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
    "initial_investment",
)

FALLBACK_SUGGESTIONS = (
    "Category mix: shift the mix toward higher-contribution categories (drinks, desserts) to lift unit contribution.",
    "Staffing: align shift schedules with the weekday, weekend and holiday demand curves from the STL forecast.",
    "Subsidy strategy: review the platform subsidy rate, since each extra point of subsidy trades margin for volume through the elasticity coefficient.",
    "Bulk purchasing: negotiate ingredient prices and reach the next volume tier to unlock the tiered discounts.",
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def select_cost_tier(monthly_orders: float) -> Dict[str, float]:
    """Pick the cost tier reached by the monthly order volume."""
    chosen = COST_TIERS[0]
    for tier in COST_TIERS:
        if monthly_orders >= tier[0]:
            chosen = tier
    threshold, discount, subsidy = chosen
    return {
        "threshold_monthly_orders": float(threshold),
        "ingredient_discount_rate": float(discount),
        "monthly_delivery_subsidy": float(subsidy),
    }


def _payback_months(initial_investment: float, monthly_cash_flow: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if monthly_cash_flow <= 0:
        return PAYBACK_NOT_REACHED_MONTHS
    return min(initial_investment / monthly_cash_flow, PAYBACK_NOT_REACHED_MONTHS)


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, KPIs and break-even figures from the forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get(
        "subsidized_price", project.avg_item_price * (1.0 - project.subsidy_rate)))
    monthly_orders = daily_orders * DAYS_PER_MONTH

    tier = select_cost_tier(monthly_orders)
    effective_ingredient_ratio = project.ingredient_cost_ratio * (1.0 - tier["ingredient_discount_rate"])

    variable_items = {
        "ingredients": price * effective_ingredient_ratio,
        "packaging": price * project.packaging_cost_ratio,
        "commission": price * project.commission_rate,
        "platform_fee": price * project.platform_fee_rate,
    }
    variable_per_order = sum(variable_items.values())
    contribution_per_order = price - variable_per_order
    contribution_margin_ratio = _safe_div(contribution_per_order, price)

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_items = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    monthly_fixed_total = sum(fixed_items.values())

    monthly_revenue = monthly_orders * price
    monthly_variable_total = monthly_orders * variable_per_order
    subsidy_income = tier["monthly_delivery_subsidy"]
    cogs_per_order = variable_items["ingredients"] + variable_items["packaging"]
    gross_profit = monthly_revenue - monthly_orders * cogs_per_order
    gross_profit_margin = _safe_div(gross_profit, monthly_revenue)

    net_profit = monthly_revenue - monthly_variable_total - monthly_fixed_total + subsidy_income
    monthly_cash_flow = net_profit + depreciation
    payback = _payback_months(project.initial_investment, monthly_cash_flow)

    fixed_net_of_subsidy = monthly_fixed_total - subsidy_income
    if contribution_per_order > 0:
        break_even_monthly = max(0.0, fixed_net_of_subsidy / contribution_per_order)
        break_even_daily = min(break_even_monthly / DAYS_PER_MONTH, UNREACHABLE_VOLUME)
    else:
        break_even_monthly = UNREACHABLE_VOLUME * DAYS_PER_MONTH
        break_even_daily = UNREACHABLE_VOLUME

    category_unit_contribution = {
        name: price * ratio * contribution_margin_ratio
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable_total,
        "monthly_fixed_cost": monthly_fixed_total,
        "monthly_depreciation": depreciation,
        "monthly_subsidy_income": subsidy_income,
        "monthly_cash_flow": monthly_cash_flow,
        "gross_profit": gross_profit,
        "fixed_cost_items": fixed_items,
        "variable_cost_items_per_order": variable_items,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_orders": break_even_monthly,
        "cost_tier": tier,
        "effective_ingredient_cost_ratio": effective_ingredient_ratio,
        "category_unit_contribution": category_unit_contribution,
        "in_store_conversion_rate": float(prediction_results.get("in_store_conversion_rate", 0.0)),
        "order_conversion_rate": float(prediction_results.get("order_conversion_rate", 0.0)),
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "initial_investment": project.initial_investment,
        "time_period_curves": list(prediction_results.get("time_period_curves", [])),
    }


def _profit_with_parameter(project: Project, name: str, value: float) -> float:
    clone = copy.copy(project)
    setattr(clone, name, value)
    prediction = predict_daily_orders(clone)
    return float(analyze_costs_and_profits(clone, prediction)["net_profit"])


def _build_suggestions(project: Project, results: Mapping[str, Any],
                       ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", 0.0))

    ing_low, ing_high = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > ing_high:
        suggestions.append(
            f"Procurement: ingredient cost ratio {_pct(project.ingredient_cost_ratio)} is above the "
            f"{_pct(ing_high)} benchmark; renegotiate supplier prices, standardize portions and use bulk tiers.")

    pack_low, pack_high = BENCHMARKS["packaging_cost_ratio"]
    if project.packaging_cost_ratio > pack_high:
        suggestions.append(
            f"Packaging: packaging cost ratio {_pct(project.packaging_cost_ratio)} exceeds the "
            f"{_pct(pack_high)} benchmark; switch to standardized packaging and bulk ordering.")

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARKS["rent_to_revenue_max"]:
            suggestions.append(
                f"Occupancy cost: rent is {_pct(rent_ratio)} of revenue (benchmark <= "
                f"{_pct(BENCHMARKS['rent_to_revenue_max'])}); renegotiate the lease or improve sales density.")
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARKS["labor_to_revenue_max"]:
            suggestions.append(
                f"Labor: core labor cost is {_pct(labor_ratio)} of revenue (benchmark <= "
                f"{_pct(BENCHMARKS['labor_to_revenue_max'])}); optimize shift scheduling against demand peaks.")
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > BENCHMARKS["marketing_to_revenue_max"]:
            suggestions.append(
                f"Promotion: promotional spend is {_pct(marketing_ratio)} of revenue (benchmark <= "
                f"{_pct(BENCHMARKS['marketing_to_revenue_max'])}); focus on targeted, measurable campaigns.")

    channel_cost = project.commission_rate + project.platform_fee_rate
    if channel_cost > BENCHMARKS["channel_cost_max"]:
        suggestions.append(
            f"Channel mix: delivery commission and platform fees total {_pct(channel_cost)}; grow private-domain "
            "ordering and membership to reduce platform dependence.")

    conv_low, _ = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < conv_low:
        suggestions.append(
            f"Traffic conversion: in-store conversion {_pct(project.conversion_rate)} is below the "
            f"{_pct(conv_low)} benchmark; improve menu display, service speed and combo offers.")

    if gross_margin < BENCHMARKS["target_gross_profit_margin"]:
        suggestions.append(
            f"Gross margin: gross profit margin {_pct(gross_margin)} is below the "
            f"{_pct(BENCHMARKS['target_gross_profit_margin'])} target; raise the share of high-margin categories.")

    if payback > BENCHMARKS["target_payback_months"]:
        suggestions.append(
            f"Investment recovery: payback of {payback:.1f} months exceeds the "
            f"{BENCHMARKS['target_payback_months']:.0f}-month target; review capital expenditure or lift volume.")

    if ranking:
        suggestions.append(
            f"Sensitivity focus: {ranking[0][0]} has the largest impact on monthly net profit; monitor it weekly.")

    for fallback in FALLBACK_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if fallback not in suggestions:
            suggestions.append(fallback)

    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank parameters by their impact on monthly net profit and build improvement suggestions.

    Each parameter is perturbed by +/-SENSITIVITY_SWING; the impact degree is the absolute
    swing in monthly net profit between the low and high cases.
    """
    ranking: List[Tuple[str, float]] = []
    for name in PARAMETER_ORDER:
        base_value = float(getattr(project, name))
        step = abs(base_value) * SENSITIVITY_SWING if base_value != 0 else SENSITIVITY_SWING
        low_profit = _profit_with_parameter(project, name, base_value - step)
        high_profit = _profit_with_parameter(project, name, base_value + step)
        ranking.append((name, float(abs(high_profit - low_profit))))

    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
