"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..core.project_models import Project
from .assumptions import (
    BENCHMARKS,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_TIERS,
    EQUIPMENT_DEPRECIATION_MONTHS,
    INGREDIENT_BULK_TIERS,
    TARGET_PAYBACK_MONTHS,
)
from .prediction_engine import predict_daily_orders

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)

FACTOR_LABELS: dict[str, str] = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily passenger flow",
    "conversion_rate": "Conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
}

SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
TOP_LEVERS = 3


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _apply_tiers(project: Project, daily_orders: float) -> tuple[float, float]:
    """Apply bulk ingredient discounts and delivery subsidy tiers."""
    ingredient = project.ingredient_cost_ratio
    for threshold, multiplier in INGREDIENT_BULK_TIERS:
        if daily_orders >= threshold:
            ingredient *= multiplier
            break
    platform = project.platform_fee_rate
    monthly_orders = daily_orders * DAYS_PER_MONTH
    for threshold, multiplier in DELIVERY_SUBSIDY_TIERS:
        if monthly_orders >= threshold:
            platform *= multiplier
            break
    return ingredient, platform


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Compute monthly economics. Costs are split into variable and fixed items.

    Payback is math.inf and break-even is math.inf when the store never pays back
    or cannot break even; no value is None.
    """
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("effective_unit_price", project.avg_item_price))

    ingredient_ratio, platform_ratio = _apply_tiers(project, orders)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio
    contribution_ratio = 1.0 - variable_ratio

    monthly_revenue = orders * DAYS_PER_MONTH * price
    variable_costs = {
        "ingredient": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
    }
    depreciation = project.initial_investment / EQUIPMENT_DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
    }
    monthly_variable = sum(variable_costs.values())
    monthly_fixed = sum(fixed_costs.values())

    gross_profit = monthly_revenue - variable_costs["ingredient"] - variable_costs["packaging"]
    gross_margin = _safe_div(gross_profit, monthly_revenue)
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    contribution_per_order = price * contribution_ratio
    if contribution_per_order > 0:
        break_even = monthly_fixed / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even = math.inf

    cost_breakdown = {**variable_costs, **fixed_costs}
    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "base_item_price": project.avg_item_price,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "variable_cost_ratio": variable_ratio,
        "contribution_margin_ratio": contribution_ratio,
        "contribution_per_order": contribution_per_order,
        "ingredient_cost_ratio_applied": ingredient_ratio,
        "platform_fee_rate_applied": platform_ratio,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
        "cost_breakdown": cost_breakdown,
    }


def _build_suggestions(
    project: Project,
    analysis: dict[str, Any],
    sensitivity: list[tuple[str, float]],
) -> list[str]:
    rules: list[str] = []
    revenue = analysis["monthly_revenue"]
    net = analysis["net_profit"]
    payback = analysis["payback_period_months"]

    if net <= 0:
        rules.append(
            f"Monthly net profit is {net:,.0f}: the store loses money at the predicted volume. "
            "Raise daily orders or reduce fixed costs before opening."
        )
    elif payback > TARGET_PAYBACK_MONTHS:
        rules.append(
            f"Payback period of {payback:.1f} months exceeds the "
            f"{TARGET_PAYBACK_MONTHS:.0f}-month target; reduce initial investment or grow volume."
        )

    gross_low, _ = BENCHMARKS["gross_profit_margin"]
    if analysis["gross_profit_margin"] < gross_low:
        rules.append(
            f"Gross profit margin of {analysis['gross_profit_margin']:.1%} is below the "
            f"{gross_low:.0%} benchmark; review menu pricing and ingredient costs."
        )

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"][1]:
        rules.append(
            "Ingredient cost ratio is above benchmark; renegotiate supplier contracts "
            "or tighten portion control."
        )
    if project.packaging_cost_ratio > BENCHMARKS["packaging_cost_ratio"][1]:
        rules.append("Packaging cost ratio is above benchmark; switch to lower-cost packaging.")
    if project.conversion_rate < BENCHMARKS["conversion_rate"][0]:
        rules.append(
            "Conversion rate is below benchmark; improve storefront display, menu layout and reviews."
        )

    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        high = BENCHMARKS["labor_revenue_ratio"][1]
        if labor_ratio > high:
            rules.append(
                f"Labor cost is {labor_ratio:.0%} of revenue (benchmark <= {high:.0%}); "
                "optimise scheduling around peak hours."
            )
        rent_ratio = project.monthly_rent / revenue
        high = BENCHMARKS["rent_revenue_ratio"][1]
        if rent_ratio > high:
            rules.append(
                f"Rent is {rent_ratio:.0%} of revenue (benchmark <= {high:.0%}); "
                "consider a smaller footprint or renegotiating the lease."
            )
        marketing_ratio = project.monthly_marketing_cost / revenue
        high = BENCHMARKS["marketing_revenue_ratio"][1]
        if marketing_ratio > high:
            rules.append(
                f"Marketing spend is {marketing_ratio:.0%} of revenue (benchmark <= {high:.0%}); "
                "shift spend towards higher-converting channels."
            )

    break_even = analysis["break_even_daily_orders"]
    orders = analysis["predicted_daily_orders"]
    if not math.isfinite(break_even):
        rules.append("Contribution per order is not positive; the store cannot break even at any volume.")
    elif break_even > orders:
        rules.append(
            f"Break-even requires {break_even:.1f} orders/day versus {orders:.1f} predicted; "
            "volume must grow to cover fixed costs."
        )

    levers: list[str] = []
    for factor, delta in [item for item in sensitivity if item[1] != 0][:TOP_LEVERS]:
        label = FACTOR_LABELS.get(factor, factor)
        levers.append(
            f"Prioritise {label} as an operating lever: a +10% change moves monthly "
            f"net profit by {delta:+,.0f}."
        )

    budget = max(0, MAX_SUGGESTIONS - len(levers))
    suggestions = rules[:budget] + levers
    if not suggestions:
        suggestions.append("All key metrics are within benchmarks; keep monitoring monthly.")
    return suggestions[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank factors by impact of a +10% change on monthly net profit.

    Returns {"suggestions": list[str], "sensitivity_analysis": list[(factor, delta_net_profit)]}.
    """
    base_net = float(analysis_results["net_profit"])
    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            impacts.append((factor, 0.0))
            continue
        variant = replace(project, **{factor: base_value * (1.0 + SENSITIVITY_STEP)})
        variant_result = analyze_costs_and_profits(variant, predict_daily_orders(variant))
        impacts.append((factor, float(variant_result["net_profit"]) - base_net))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
