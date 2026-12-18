"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.benchmarks import DAYS_PER_MONTH
from ..core.project_models import Project
from .prediction_engine import get_scenario, predict_daily_orders

DEPRECIATION_MONTHS = 36

# Tiered cost structures: (monthly order threshold, discount), highest threshold first.
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((9000.0, 0.10), (6000.0, 0.05))
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((7500.0, 0.20), (5000.0, 0.10))

SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
)
SENSITIVITY_SWING = 0.10


def _tier_discount(volume: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, discount in tiers:
        if volume >= threshold:
            return discount
    return 0.0


def effective_cost_ratios(project: Project, monthly_orders: float) -> Dict[str, float]:
    """Cost ratios after applying volume-based ingredient discounts and delivery subsidies."""
    ingredient_discount = _tier_discount(monthly_orders, INGREDIENT_BULK_TIERS)
    fee_rebate = _tier_discount(monthly_orders, DELIVERY_SUBSIDY_TIERS)
    return {
        "ingredient": float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount),
        "packaging": float(project.packaging_cost_ratio),
        "commission": float(project.commission_rate),
        "platform_fee": float(project.platform_fee_rate) * (1.0 - fee_rebate),
        "ingredient_discount": ingredient_discount,
        "platform_fee_rebate": fee_rebate,
    }


def monthly_fixed_costs(project: Project) -> Dict[str, float]:
    """Fixed monthly costs including equipment depreciation."""
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    return {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "total": rent + labor + marketing + depreciation,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, object]) -> Dict[str, object]:
    """Compute revenue, cost structure, profit, payback and break-even figures."""
    daily = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(project.avg_item_price)
    monthly_orders = daily * DAYS_PER_MONTH
    ratios = effective_cost_ratios(project, monthly_orders)
    variable_ratio = ratios["ingredient"] + ratios["packaging"] + ratios["commission"] + ratios["platform_fee"]

    fixed = monthly_fixed_costs(project)
    revenue = monthly_orders * price

    breakdown = {
        "ingredient": revenue * ratios["ingredient"],
        "packaging": revenue * ratios["packaging"],
        "commission": revenue * ratios["commission"],
        "platform_fee": revenue * ratios["platform_fee"],
        "rent": fixed["rent"],
        "labor": fixed["labor"],
        "marketing": fixed["marketing"],
        "depreciation": fixed["depreciation"],
    }
    variable_total = breakdown["ingredient"] + breakdown["packaging"] + breakdown["commission"] + breakdown["platform_fee"]
    fixed_total = fixed["total"]

    gross_profit = revenue - breakdown["ingredient"] - breakdown["packaging"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total
    annual_net_profit = net_profit * 12

    contribution_per_order = price * (1.0 - variable_ratio)
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0

    investment = float(project.initial_investment)
    if investment <= 0:
        payback_months = 0.0
    elif net_profit > 0:
        payback_months = investment / net_profit
    else:
        payback_months = float("inf")

    if contribution_per_order > 0:
        break_even_daily = fixed_total / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = float("inf")

    if variable_ratio < 1.0:
        break_even_revenue = fixed_total / (1.0 - variable_ratio)
    else:
        break_even_revenue = float("inf")

    if math.isfinite(break_even_daily) and daily > 0:
        margin_of_safety = (daily - break_even_daily) / daily
    elif math.isfinite(break_even_daily):
        margin_of_safety = 0.0
    else:
        margin_of_safety = -1.0

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "customer_unit_price": float(prediction_results.get("customer_unit_price", price)),
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "variable_cost_ratio": variable_ratio,
        "effective_ingredient_ratio": ratios["ingredient"],
        "ingredient_discount": ratios["ingredient_discount"],
        "platform_fee_rebate": ratios["platform_fee_rebate"],
        "monthly_fixed_costs": fixed_total,
        "cost_breakdown": breakdown,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "annual_net_profit": annual_net_profit,
        "payback_period_months": payback_months,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project: Project, analysis: Dict[str, object], ranking: List[Tuple[str, float]]) -> List[str]:
    """Data-driven operational suggestions, padded to 3-5 items."""
    revenue = float(analysis.get("monthly_revenue", 0.0))
    gross_margin = float(analysis.get("gross_profit_margin", 0.0))
    payback = float(analysis.get("payback_period_months", float("inf")))
    margin_of_safety = float(analysis.get("margin_of_safety", 0.0))
    ingredient = float(analysis.get("effective_ingredient_ratio", project.ingredient_cost_ratio))

    data_driven: List[str] = []
    if gross_margin < 0.65 or ingredient > 0.32:
        data_driven.append(
            f"Effective ingredient cost is {ingredient:.1%} of revenue and gross margin is "
            f"{gross_margin:.1%}; negotiate bulk supply contracts, standardize portions and reduce waste."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue
        channel_ratio = project.commission_rate + project.platform_fee_rate
        if rent_ratio > 0.12:
            data_driven.append(
                f"Rent takes {rent_ratio:.1%} of revenue (target below 12%); renegotiate lease terms "
                "or evaluate a site with higher traffic."
            )
        if labor_ratio > 0.25:
            data_driven.append(
                f"Labor cost is {labor_ratio:.1%} of revenue; align staffing with peak-hour order curves "
                "and cross-train staff."
            )
        if channel_ratio > 0.25:
            data_driven.append(
                f"Platform commission and fees total {channel_ratio:.1%} of price; grow private-domain "
                "membership and direct ordering to reduce channel dependence."
            )
        if marketing_ratio > 0.08:
            data_driven.append(
                f"Marketing spend is {marketing_ratio:.1%} of revenue; shift budget toward tactics with "
                "measurable order uplift."
            )
    if not payback < float("inf") or payback > 24:
        data_driven.append(
            "Payback period is long or undefined; prioritize actions that raise daily orders "
            "and average item price."
        )
    if margin_of_safety < 0.2:
        data_driven.append(
            f"Margin of safety is only {margin_of_safety:.1%}; add peak-period promotions to lift "
            "volume above the break-even level."
        )
    if ranking:
        top_name = ranking[0][0]
        data_driven.append(
            f"Net profit is most sensitive to '{top_name}'; monitor it weekly and set early-warning thresholds."
        )
    subsidy = get_scenario()["subsidy_rate"]
    data_driven.append(
        f"Platform subsidy is set at {subsidy:.1%}; confirm that the incremental orders it generates "
        "cover the subsidy cost."
    )

    fallback = [
        "Raise average item price through bundle upselling and add-on sales.",
        "Add weekend and holiday promotions to smooth order volume across the week.",
        "Diversify the category mix to lift in-store conversion.",
        "Track contribution margin by category and prune low-margin items.",
    ]
    suggestions = data_driven[:5]
    for item in fallback:
        if len(suggestions) >= 3:
            break
        if item not in suggestions:
            suggestions.append(item)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, object]) -> Dict[str, object]:
    """Rank factors by the swing in monthly net profit caused by a +/-10% change.

    Returns:
        "sensitivity_analysis": list of (factor name, net profit swing) sorted by absolute impact.
        "suggestions": 3-5 operational improvement suggestions.
        "key_factors": names of the three most influential factors.
    """
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        low_project = project.with_changes(**{factor: base_value * (1.0 - SENSITIVITY_SWING)})
        high_project = project.with_changes(**{factor: base_value * (1.0 + SENSITIVITY_SWING)})
        swing = _net_profit_for(high_project) - _net_profit_for(low_project)
        ranking.append((factor, round(float(swing), 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "sensitivity_analysis": ranking,
        "suggestions": suggestions,
        "key_factors": [name for name, _ in ranking[:3]],
    }
