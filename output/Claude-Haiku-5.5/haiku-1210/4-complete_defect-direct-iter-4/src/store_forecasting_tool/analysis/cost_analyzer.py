"""Cost structure analysis, profit forecasting, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.constants import (
    DAYS_PER_MONTH,
    DELIVERY_REBATE_ORDER_THRESHOLD,
    DELIVERY_REBATE_PER_ORDER,
    DEPRECIATION_MONTHS,
    GROSS_MARGIN_BENCHMARK,
    INGREDIENT_TIERS,
    PAYBACK_BENCHMARK_MONTHS,
    RENT_TO_REVENUE_BENCHMARK,
    SCENARIO_FACTORS,
    SENSITIVITY_PERTURBATION,
)
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

# Parameters whose marginal effect on net profit is measured.
SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "subsidy_rate",
    "price_elasticity",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)
ZERO_BASE_STEP = 0.01


def _ingredient_ratio(base_ratio: float, monthly_revenue: float) -> float:
    """Tiered cost structure: bulk-purchase discount on ingredient cost ratio."""
    for threshold, multiplier in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            return base_ratio * multiplier
    return base_ratio


def _payback_months(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return float("inf")
    return initial_investment / net_profit


def compute_monthly_economics(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Compute unit contribution and monthly P&L for a given volume and price."""
    orders = max(0.0, float(daily_orders))
    price = max(0.0, float(unit_price))
    monthly_orders = orders * DAYS_PER_MONTH
    revenue = price * monthly_orders

    # Variable costs (per order)
    ingredient_ratio = _ingredient_ratio(float(project.ingredient_cost_ratio), revenue)
    ingredient_cost = price * ingredient_ratio
    packaging_cost = price * float(project.packaging_cost_ratio)
    commission = price * float(project.commission_rate)
    platform_fee = price * float(project.platform_fee_rate)
    rebate = DELIVERY_REBATE_PER_ORDER if monthly_orders >= DELIVERY_REBATE_ORDER_THRESHOLD else 0.0
    variable_per_order = ingredient_cost + packaging_cost + commission + platform_fee - rebate
    contribution_per_order = price - variable_per_order
    monthly_variable = variable_per_order * monthly_orders

    # Fixed costs (monthly)
    fixed_costs = {
        "rent": float(project.monthly_rent),
        "core_labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "equipment_depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
    }
    monthly_fixed = sum(fixed_costs.values())

    cogs = (ingredient_cost + packaging_cost) * monthly_orders
    gross_profit = revenue - cogs
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    contribution_margin_ratio = contribution_per_order / price if price > 0 else 0.0
    net_profit = revenue - monthly_variable - monthly_fixed

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "unit_variable_costs": {
            "ingredient": ingredient_cost,
            "packaging": packaging_cost,
            "commission": commission,
            "platform_fee": platform_fee,
            "delivery_rebate": -rebate,
        },
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "monthly_variable_costs": monthly_variable,
        "fixed_costs": fixed_costs,
        "monthly_fixed_costs": monthly_fixed,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse fixed/variable costs, margins, net profit, payback and break-even."""
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("effective_item_price", project.avg_item_price))

    econ = compute_monthly_economics(project, orders, price)
    payback = _payback_months(float(project.initial_investment), econ["net_profit"])

    contribution = econ["contribution_per_order"]
    monthly_fixed = econ["monthly_fixed_costs"]
    if contribution > 0:
        break_even = monthly_fixed / (contribution * DAYS_PER_MONTH)
    else:
        break_even = float("inf")

    scenarios = []
    for factor in SCENARIO_FACTORS:
        scen_orders = orders * factor
        scen = compute_monthly_economics(project, scen_orders, price)
        scenarios.append({
            "volume_factor": factor,
            "daily_orders": scen_orders,
            "monthly_net_profit": scen["net_profit"],
        })

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": econ["monthly_revenue"],
        "gross_profit": econ["gross_profit"],
        "monthly_variable_costs": econ["monthly_variable_costs"],
        "monthly_fixed_costs": monthly_fixed,
        "fixed_costs": econ["fixed_costs"],
        "variable_cost_per_order": econ["variable_cost_per_order"],
        "unit_variable_costs": econ["unit_variable_costs"],
        "contribution_per_order": contribution,
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "break_even_daily_orders": break_even,
        "scenarios": scenarios,
        "period_volumes": prediction_results.get("period_volumes", {}),
        "weekly_factors": prediction_results.get("weekly_factors", {}),
        "fluctuation_curve": prediction_results.get("fluctuation_curve", []),
    }


def _fmt_orders(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "not reachable"


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank parameters by their effect on monthly net profit and build suggestions.

    Each factor is raised by SENSITIVITY_PERTURBATION; the resulting change in
    net profit (in % of the base net profit magnitude) is reported.
    """
    base_net = float(analysis_results["net_profit"])
    denominator = max(abs(base_net), 1.0)

    impacts: List[Tuple[str, float]] = []
    for attr in SENSITIVITY_FACTORS:
        original = float(getattr(project, attr))
        if original != 0.0:
            new_value = original * (1.0 + SENSITIVITY_PERTURBATION)
        else:
            new_value = ZERO_BASE_STEP
        changed = replace(project, **{attr: new_value})
        prediction = predict_daily_orders(changed)
        result = analyze_costs_and_profits(changed, prediction)
        delta_pct = (result["net_profit"] - base_net) / denominator * 100.0
        impacts.append((attr, round(delta_pct, 4)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project: Project, results: dict, impacts: List[Tuple[str, float]]) -> List[str]:
    tips: List[str] = []
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    margin = float(results["gross_profit_margin"])
    revenue = float(results["monthly_revenue"])

    if net <= 0:
        tips.append(
            f"Monthly net profit is negative ({net:,.0f}). Predicted volume of {orders:.1f} "
            f"orders/day is below break-even volume ({_fmt_orders(break_even)} orders/day); "
            f"prioritise traffic and conversion growth or reduce fixed costs."
        )
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        tips.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS}-month "
            f"benchmark; consider a lower investment or higher margin."
        )
    if math.isfinite(break_even) and orders > 0 and break_even / orders > 0.8:
        tips.append(
            f"Safety margin is thin: break-even ({break_even:.1f} orders/day) is "
            f"{break_even / orders:.0%} of predicted volume."
        )
    if margin < GROSS_MARGIN_BENCHMARK:
        tips.append(
            f"Gross profit margin of {margin:.1%} is below the {GROSS_MARGIN_BENCHMARK:.0%} "
            f"benchmark; review ingredient and packaging costs or pricing."
        )
    if revenue > 0:
        rent_ratio = float(project.monthly_rent) / revenue
        low, high = RENT_TO_REVENUE_BENCHMARK
        if rent_ratio > high:
            tips.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {low:.0%}-{high:.0%}); "
                f"renegotiate rent or improve sales density."
            )
    if impacts:
        top_name, top_delta = impacts[0]
        direction = "increases" if top_delta >= 0 else "decreases"
        tips.append(
            f"Most sensitive factor: {top_name}. A +{SENSITIVITY_PERTURBATION:.0%} change "
            f"{direction} net profit by about {abs(top_delta):.1f}% of its base value; "
            f"prioritise managing this lever."
        )
    if not tips:
        tips.append("All key indicators are within benchmark ranges; maintain current operating parameters.")
    return tips
