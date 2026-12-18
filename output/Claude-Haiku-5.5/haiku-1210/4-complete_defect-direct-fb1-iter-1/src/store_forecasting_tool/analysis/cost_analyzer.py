"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from ..core.project_models import Project
from .prediction_engine import (
    DAYS_PER_MONTH,
    customer_unit_price,
    normalize_key,
    predict_daily_orders,
)

DEPRECIATION_MONTHS = 36

# Tiered cost structures: (threshold, discount)
BULK_INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((500000.0, 0.05), (300000.0, 0.03))
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((300.0, 0.20), (150.0, 0.10))

CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "main_meal": 1.00,
    "combo": 1.20,
    "drink": 0.50,
    "dessert": 0.70,
    "snack": 0.60,
}

GROSS_MARGIN_BENCHMARK = 0.60
NET_MARGIN_BENCHMARK = 0.10
PAYBACK_BENCHMARK_MONTHS = 24.0
RENT_RATIO_BENCHMARK = 0.12
LABOR_RATIO_BENCHMARK = 0.25
SAFETY_MARGIN_BENCHMARK = 0.20

SCENARIO_FRACTIONS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)
SENSITIVITY_STEP = 0.10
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
    "price_elasticity",
    "category_influence_factor",
)


def _tier_discount(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, discount in tiers:
        if value >= threshold:
            return discount
    return 0.0


def _monthly_cost_structure(project: Project, daily_orders: float) -> Dict[str, Any]:
    """Monthly revenue, variable and fixed costs, and profits at a given order volume."""
    orders = max(float(daily_orders), 0.0)
    unit_price = customer_unit_price(project)
    revenue = orders * DAYS_PER_MONTH * unit_price

    bulk_discount = _tier_discount(revenue, BULK_INGREDIENT_TIERS)
    delivery_discount = _tier_discount(orders, DELIVERY_SUBSIDY_TIERS)

    variable = {
        "ingredients": revenue * project.ingredient_cost_ratio * (1.0 - bulk_discount),
        "packaging": revenue * project.packaging_cost_ratio,
        "commission": revenue * project.commission_rate,
        "platform_fees": revenue * project.platform_fee_rate * (1.0 - delivery_discount),
    }
    fixed = {
        "rent": project.monthly_rent,
        "equipment_depreciation": project.initial_investment / DEPRECIATION_MONTHS,
        "core_labor": project.monthly_labor_cost,
        "promotion": project.monthly_marketing_cost,
    }
    variable_total = sum(variable.values())
    fixed_total = sum(fixed.values())
    gross_profit = revenue - variable["ingredients"] - variable["packaging"]
    net_profit = revenue - variable_total - fixed_total

    return {
        "unit_price": unit_price,
        "revenue": revenue,
        "bulk_discount": bulk_discount,
        "delivery_discount": delivery_discount,
        "variable": variable,
        "variable_total": variable_total,
        "fixed": fixed,
        "fixed_total": fixed_total,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
    }


def _nominal_variable_ratio(project: Project) -> float:
    return (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )


def analyze_costs_and_profits(
    project: Project, prediction_results: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Analyse costs, profit, payback and break-even for a project.

    Returns a dictionary whose key values are never None. A store that never pays
    back reports ``payback_period_months`` as ``float('inf')``.
    """
    if prediction_results is None:
        prediction_results = predict_daily_orders(project)
    daily_orders = float(prediction_results["predicted_daily_orders"])

    cost = _monthly_cost_structure(project, daily_orders)
    unit_price = cost["unit_price"]
    revenue = cost["revenue"]
    variable_total = cost["variable_total"]
    fixed_total = cost["fixed_total"]

    if revenue > 0:
        variable_ratio = variable_total / revenue
        gross_margin = cost["gross_profit"] / revenue
    else:
        variable_ratio = _nominal_variable_ratio(project)
        gross_margin = 0.0

    net_profit = cost["net_profit"]
    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = float("inf")

    contribution_per_order = unit_price * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        break_even_orders = (fixed_total / DAYS_PER_MONTH) / contribution_per_order
    else:
        break_even_orders = float("inf")

    if daily_orders > 0 and math.isfinite(break_even_orders):
        safety_margin = (daily_orders - break_even_orders) / daily_orders
    else:
        safety_margin = -1.0

    scenarios: List[Dict[str, float]] = []
    for fraction in SCENARIO_FRACTIONS:
        scenario_orders = daily_orders * fraction
        scenario = _monthly_cost_structure(project, scenario_orders)
        scenarios.append(
            {
                "daily_orders": scenario_orders,
                "revenue": scenario["revenue"],
                "total_cost": scenario["variable_total"] + scenario["fixed_total"],
                "net_profit": scenario["net_profit"],
            }
        )

    category_contribution = {
        name: unit_price * CATEGORY_PRICE_INDEX.get(normalize_key(name), 1.0) * (1.0 - variable_ratio)
        for name in project.categories
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": cost["gross_profit"],
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "annual_net_profit": net_profit * 12.0,
        "net_profit_margin": (net_profit / revenue) if revenue > 0 else 0.0,
        "variable_cost_ratio": variable_ratio,
        "variable_cost_breakdown": dict(cost["variable"]),
        "fixed_cost_breakdown": dict(cost["fixed"]),
        "bulk_ingredient_discount": cost["bulk_discount"],
        "delivery_subsidy_discount": cost["delivery_discount"],
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": (1.0 - variable_ratio),
        "category_unit_contribution": category_contribution,
        "break_even_daily_orders": break_even_orders,
        "safety_margin_ratio": safety_margin,
        "break_even_scenarios": scenarios,
        "weekday_orders": prediction_results.get("weekday_orders"),
        "weekend_orders": prediction_results.get("weekend_orders"),
        "holiday_orders": prediction_results.get("holiday_orders"),
    }


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Measure how a +10% change in each factor moves monthly net profit.

    Returns:
        suggestions: actionable text recommendations (list[str])
        sensitivity_analysis: (factor name, net profit change in %) pairs, ranked by
            absolute impact, largest first.
    """
    baseline = float(analysis_results["net_profit"])
    denominator = max(abs(baseline), 1.0)

    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            ranking.append((factor, 0.0))
            continue
        perturbed = project.with_changes(**{factor: base_value * (1.0 + SENSITIVITY_STEP)})
        perturbed_results = analyze_costs_and_profits(perturbed, predict_daily_orders(perturbed))
        change_pct = (perturbed_results["net_profit"] - baseline) / denominator * 100.0
        ranking.append((factor, round(change_pct, 4)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results["gross_profit_margin"])
    net_profit = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results.get("break_even_daily_orders", float("inf")))

    if gross_margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} is below the {GROSS_MARGIN_BENCHMARK:.0%} "
            "benchmark: review ingredient and packaging costs or raise menu prices."
        )
    else:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} meets the {GROSS_MARGIN_BENCHMARK:.0%} benchmark."
        )

    if net_profit <= 0:
        suggestions.append(
            "The store is loss-making at the predicted volume: increase order volume, "
            "reduce fixed costs or renegotiate rent and labor."
        )
    elif net_profit / max(revenue, 1.0) < NET_MARGIN_BENCHMARK:
        suggestions.append(
            f"Net profit margin is {net_profit / max(revenue, 1.0):.1%}, below the "
            f"{NET_MARGIN_BENCHMARK:.0%} benchmark."
        )

    if math.isinf(payback):
        suggestions.append(
            "The initial investment is never recovered at current volumes; the project needs "
            "a revised operating plan before investment."
        )
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month target."
        )

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            suggestions.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}): "
                "negotiate rent or look for a location with higher traffic."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            suggestions.append(
                f"Labor takes {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}): "
                "optimise staffing schedules."
            )

    if math.isinf(break_even):
        suggestions.append("Contribution per order is non-positive, so break-even cannot be reached.")
    elif predicted > 0 and predicted < break_even * (1.0 + SAFETY_MARGIN_BENCHMARK):
        suggestions.append(
            f"Safety margin is thin: predicted {predicted:.1f} orders/day versus break-even "
            f"{break_even:.1f}. Build buffer through marketing or conversion improvements."
        )

    if project.platform_subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy of {project.platform_subsidy_rate:.1%} is high; "
            "test a lower subsidy to protect unit economics."
        )

    if ranking and ranking[0][1] != 0.0:
        factor, impact = ranking[0]
        direction = "improves" if impact > 0 else "worsens"
        suggestions.append(
            f"Most sensitive factor: {factor} (+10% {direction} net profit by {impact:+.2f}%). "
            "Prioritise managing this driver."
        )
    return suggestions
