"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS_PER_YEAR = 12
SENSITIVITY_STEP = 0.10
SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
    "subsidy_rate",
    "category_influence",
)
# Tiered cost structures: (threshold, value); the highest threshold reached applies.
INGREDIENT_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.00),     # below 80 orders/day: list price
    (80.0, 0.03),    # bulk purchasing discount
    (150.0, 0.06),
    (250.0, 0.10),
)
DELIVERY_REBATE_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.00),        # monthly revenue thresholds -> platform fee rebate (rate points)
    (200000.0, 0.01),
    (400000.0, 0.02),
)


def _tier_rate(tiers: Tuple[Tuple[float, float], ...], value: float) -> float:
    rate = tiers[0][1]
    for threshold, tier_value in tiers:
        if value >= threshold:
            rate = tier_value
    return rate


def _financials(project: Project, daily_orders: float) -> Dict[str, Any]:
    daily = max(0.0, float(daily_orders))
    price = project.avg_item_price * (1.0 - project.subsidy_rate)
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _tier_rate(INGREDIENT_DISCOUNT_TIERS, daily)
    rebate = _tier_rate(DELIVERY_REBATE_TIERS, revenue)
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_rate = max(0.0, project.platform_fee_rate - rebate)

    variable_breakdown = {
        "ingredients": revenue * ingredient_rate,
        "packaging": revenue * project.packaging_cost_ratio,
        "commission": revenue * project.commission_rate,
        "platform_fees": revenue * platform_rate,
    }
    variable_rate = (
        ingredient_rate + project.packaging_cost_ratio + project.commission_rate + platform_rate
    )
    variable_costs = sum(variable_breakdown.values())

    years = project.equipment_depreciation_years
    depreciation = (
        project.initial_investment / (years * DEPRECIATION_MONTHS_PER_YEAR) if years > 0 else 0.0
    )
    fixed_breakdown = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "promotion": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    fixed_costs = sum(fixed_breakdown.values())

    gross_profit = revenue - variable_breakdown["ingredients"] - variable_breakdown["packaging"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    contribution = revenue - variable_costs
    net_profit = contribution - fixed_costs

    contribution_per_order = price * (1.0 - variable_rate)
    contribution_margin_rate = contribution_per_order / price if price > 0 else 0.0

    cash_flow = net_profit + depreciation
    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = project.initial_investment / cash_flow
    else:
        payback = math.inf

    if contribution_per_order > 0:
        break_even = fixed_costs / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even = math.inf

    return {
        "daily_orders": daily,
        "price": price,
        "revenue": revenue,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "variable_costs": variable_costs,
        "variable_breakdown": variable_breakdown,
        "variable_rate": variable_rate,
        "fixed_costs": fixed_costs,
        "fixed_breakdown": fixed_breakdown,
        "contribution": contribution,
        "net_profit": net_profit,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_rate": contribution_margin_rate,
        "payback": payback,
        "break_even": break_even,
        "ingredient_discount": ingredient_discount,
        "rebate": rebate,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute monthly profitability KPIs from the forecast.

    Net profit and revenue are monthly figures. Payback is measured on cash flow
    (net profit plus depreciation). No returned value is None; a store that never
    pays back reports ``math.inf`` as the payback period.
    """
    daily = float(prediction_results["predicted_daily_orders"])
    f = _financials(project, daily)
    return {
        "predicted_daily_orders": daily,
        "avg_item_price": f["price"],
        "customer_unit_price": f["price"],
        "gross_profit_margin": f["gross_margin"],
        "net_profit": f["net_profit"],
        "payback_period_months": f["payback"],
        "monthly_revenue": f["revenue"],
        "monthly_gross_profit": f["gross_profit"],
        "monthly_variable_costs": f["variable_costs"],
        "monthly_fixed_costs": f["fixed_costs"],
        "variable_cost_rate": f["variable_rate"],
        "variable_cost_breakdown": f["variable_breakdown"],
        "fixed_cost_breakdown": f["fixed_breakdown"],
        "contribution_per_order": f["contribution_per_order"],
        "contribution_margin_rate": f["contribution_margin_rate"],
        "break_even_daily_orders": f["break_even"],
        "ingredient_discount": f["ingredient_discount"],
        "platform_fee_rebate": f["rebate"],
    }


def _build_suggestions(project: Project, results: Dict[str, Any],
                       ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    margin = results["gross_profit_margin"]
    low, high = BENCHMARKS["gross_margin"]
    if margin < low:
        suggestions.append(
            f"Gross profit margin {margin:.1%} is below the {low:.0%}-{high:.0%} benchmark: "
            "renegotiate ingredient prices, tighten portion control or adjust menu pricing."
        )

    revenue = results["monthly_revenue"]
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        _, rent_high = BENCHMARKS["rent_to_revenue"]
        if rent_ratio > rent_high:
            suggestions.append(
                f"Rent is {rent_ratio:.1%} of revenue (benchmark <= {rent_high:.0%}): "
                "seek a lower rent, a shorter lease or a revenue-linked rent structure."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        _, labor_high = BENCHMARKS["labor_to_revenue"]
        if labor_ratio > labor_high:
            suggestions.append(
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark <= {labor_high:.0%}): "
                "optimise shift scheduling and cross-train core staff."
            )

    if results["net_profit"] < 0:
        break_even = results["break_even_daily_orders"]
        if math.isfinite(break_even):
            suggestions.append(
                f"Monthly net profit is negative: the store needs about {break_even:.0f} orders per day "
                f"to break even versus a forecast of {results['predicted_daily_orders']:.0f}."
            )
        else:
            suggestions.append(
                "Monthly net profit is negative and contribution per order is not positive: "
                "revise pricing or variable cost ratios."
            )

    payback = results["payback_period_months"]
    _, payback_target = BENCHMARKS["payback_months"]
    if not math.isfinite(payback):
        suggestions.append(
            "The initial investment does not pay back under current assumptions; "
            "review the cost structure before committing capital."
        )
    elif payback > payback_target:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {payback_target:.0f}-month target: "
            "consider lowering the initial investment or improving daily order volume."
        )

    if project.subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy of {project.subsidy_rate:.0%} lowers the customer price; "
            "confirm that the subsidy is sustainable for the store's margin."
        )
    if project.commission_rate + project.platform_fee_rate > 0.25:
        suggestions.append(
            "Commission and platform fees exceed 25% of revenue: negotiate better platform terms."
        )

    if ranking:
        top_factor, top_impact = ranking[0]
        suggestions.append(
            f"Net profit is most sensitive to '{top_factor}' (about {abs(top_impact):.1%} change "
            "per 10% adjustment): monitor and control this factor closely."
        )

    if not suggestions:
        suggestions.append(
            "All key indicators are within benchmark ranges; maintain the current operating strategy."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by their effect on monthly net profit of a +10% change.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, impact), ...]}``
    where impact is the relative change in net profit (scaled by |base net profit|,
    at least 1) and the list is sorted by absolute impact, largest first.
    """
    base_net_profit = float(analysis_results["net_profit"])
    scale = max(abs(base_net_profit), 1.0)

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = float(getattr(project, factor))
        if value == 0:
            impacts.append((factor, 0.0))
            continue
        changed = replace(project, **{factor: value * (1.0 + SENSITIVITY_STEP)})
        changed_prediction = predict_daily_orders(changed)
        changed_results = analyze_costs_and_profits(changed, changed_prediction)
        delta = (changed_results["net_profit"] - base_net_profit) / scale
        impacts.append((factor, round(delta, 4)))

    ranking = sorted(impacts, key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
