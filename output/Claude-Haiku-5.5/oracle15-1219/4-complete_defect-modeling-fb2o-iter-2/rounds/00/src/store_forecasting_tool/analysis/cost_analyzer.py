"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..core.benchmarks import benchmark_value
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 3
PERTURBATION_RATE = 0.10

# Tiered cost structures: (minimum monthly revenue, value), highest tier first.
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = (
    (300000.0, 0.05),  # 5% ingredient discount
    (150000.0, 0.03),  # 3% ingredient discount
)
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = (
    (200000.0, 2000.0),  # monthly delivery subsidy (CNY)
    (100000.0, 800.0),
)

SCENARIO_MULTIPLIERS: tuple[tuple[str, float], ...] = (
    ("Pessimistic (-40% orders)", 0.6),
    ("Conservative (-20% orders)", 0.8),
    ("Base case", 1.0),
    ("Optimistic (+20% orders)", 1.2),
    ("Strong (+40% orders)", 1.4),
)

SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer traffic"),
    ("conversion_rate", "Order conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("initial_investment", "Initial investment"),
)


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _tier_value(revenue: float, tiers: tuple[tuple[float, float], ...], default: float) -> float:
    for threshold, value in tiers:
        if revenue >= threshold:
            return value
    return default


def compute_fixed_costs(project: Project) -> dict[str, float]:
    """Monthly fixed costs; equipment depreciation spreads the investment."""
    return {
        "rent": project.monthly_rent,
        "equipment_depreciation": project.initial_investment / (DEPRECIATION_YEARS * 12),
        "core_labor": project.monthly_labor_cost,
        "promotion": project.monthly_marketing_cost,
    }


def _monthly_economics(project: Project, daily_orders: float, price: float) -> dict[str, Any]:
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _tier_value(revenue, INGREDIENT_BULK_TIERS, 0.0)
    delivery_subsidy = _tier_value(revenue, DELIVERY_SUBSIDY_TIERS, 0.0)

    per_order = {
        "ingredients": price * project.ingredient_cost_ratio * (1.0 - ingredient_discount),
        "packaging": price * project.packaging_cost_ratio,
        "commissions": price * project.commission_rate,
        "platform_fees": price * project.platform_fee_rate,
    }
    variable_per_order = sum(per_order.values())
    fixed = compute_fixed_costs(project)
    monthly_fixed = sum(fixed.values())
    variable_total = variable_per_order * monthly_orders
    total_cost = variable_total + monthly_fixed - delivery_subsidy
    net_profit = revenue - total_cost
    gross_profit = revenue - (per_order["ingredients"] + per_order["packaging"]) * monthly_orders

    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_discount": ingredient_discount,
        "delivery_subsidy": delivery_subsidy,
        "per_order": per_order,
        "variable_per_order": variable_per_order,
        "fixed": fixed,
        "monthly_fixed": monthly_fixed,
        "variable_total": variable_total,
        "total_cost": total_cost,
        "net_profit": net_profit,
        "gross_profit": gross_profit,
    }


def _cost_items(project: Project, econ: dict[str, Any]) -> list[dict[str, Any]]:
    fixed = econ["fixed"]
    per_order = econ["per_order"]
    monthly_orders = econ["monthly_orders"]
    return [
        {"name": "Rent", "category": "rent", "amount": fixed["rent"], "cost_behavior": "fixed"},
        {"name": "Equipment depreciation", "category": "equipment",
         "amount": fixed["equipment_depreciation"], "cost_behavior": "fixed"},
        {"name": "Core personnel salaries", "category": "personnel",
         "amount": fixed["core_labor"], "cost_behavior": "fixed"},
        {"name": "Promotional expenses", "category": "promotion",
         "amount": fixed["promotion"], "cost_behavior": "fixed"},
        {"name": "Ingredients", "category": "ingredients",
         "amount": per_order["ingredients"] * monthly_orders, "cost_behavior": "variable"},
        {"name": "Packaging", "category": "packaging",
         "amount": per_order["packaging"] * monthly_orders, "cost_behavior": "variable"},
        {"name": "Commissions", "category": "commission",
         "amount": per_order["commissions"] * monthly_orders, "cost_behavior": "variable"},
        {"name": "Platform fees", "category": "platform",
         "amount": per_order["platform_fees"] * monthly_orders, "cost_behavior": "variable"},
    ]


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs, cost structure, contribution margin and break-even data.

    Monetary values are in CNY; monthly figures use 30 operating days.
    Ratios and margins are returned as percentages (e.g. 45.0 = 45%).
    """
    daily_orders = _as_float(prediction_results.get("predicted_daily_orders"))
    price = _as_float(prediction_results.get("customer_unit_price"), project.avg_item_price)
    if price <= 0:
        price = project.avg_item_price

    econ = _monthly_economics(project, daily_orders, price)
    revenue = econ["revenue"]
    net_profit = econ["net_profit"]

    gross_margin = econ["gross_profit"] / revenue * 100.0 if revenue > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    contribution_per_order = price - econ["variable_per_order"]
    contribution_ratio = contribution_per_order / price * 100.0 if price > 0 else 0.0

    if contribution_per_order > 0:
        break_even_daily = econ["monthly_fixed"] / DAYS_PER_MONTH / contribution_per_order
        break_even_revenue = break_even_daily * price * DAYS_PER_MONTH
    else:
        break_even_daily = math.inf
        break_even_revenue = math.inf

    scenarios = []
    for label, multiplier in SCENARIO_MULTIPLIERS:
        scenario_orders = daily_orders * multiplier
        scenario = _monthly_economics(project, scenario_orders, price)
        scenarios.append({
            "scenario_name": label,
            "order_volume": float(scenario_orders),
            "total_revenue": float(scenario["revenue"]),
            "total_cost": float(scenario["total_cost"]),
            "profit": float(scenario["net_profit"]),
        })

    return {
        "predicted_daily_orders": float(daily_orders),
        "avg_item_price": float(price),
        "customer_unit_price": float(price),
        "gross_profit_margin": float(gross_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "monthly_revenue": float(revenue),
        "monthly_gross_profit": float(econ["gross_profit"]),
        "monthly_fixed_costs": float(econ["monthly_fixed"]),
        "monthly_variable_costs": float(econ["variable_total"]),
        "variable_cost_per_order": float(econ["variable_per_order"]),
        "contribution_per_order": float(contribution_per_order),
        "contribution_margin_ratio": float(contribution_ratio),
        "ingredient_discount_rate": float(econ["ingredient_discount"]),
        "delivery_subsidy": float(econ["delivery_subsidy"]),
        "break_even_daily_orders": float(break_even_daily),
        "break_even_monthly_revenue": float(break_even_revenue),
        "break_even_scenarios": scenarios,
        "cost_items": _cost_items(project, econ),
    }


def _evaluate(project: Project) -> dict:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _build_suggestions(project: Project, results: dict, ranking: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    net_profit = _as_float(results.get("net_profit"))
    revenue = _as_float(results.get("monthly_revenue"))
    payback = float(results.get("payback_period_months", math.inf))
    gross_margin = _as_float(results.get("gross_profit_margin"))
    predicted = _as_float(results.get("predicted_daily_orders"))
    break_even = float(results.get("break_even_daily_orders", math.inf))

    if net_profit < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net_profit:,.0f} CNY). Reduce fixed costs "
            "or raise order volume before committing to this location."
        )
    if math.isinf(payback) or payback > benchmark_value("payback_period_months"):
        suggestions.append(
            "Payback period exceeds the benchmark target "
            f"({benchmark_value('payback_period_months'):.0f} months). Consider a lower "
            "initial investment or a higher-traffic site."
        )
    if gross_margin < benchmark_value("gross_profit_margin"):
        suggestions.append(
            f"Gross profit margin ({gross_margin:.1f}%) is below the industry benchmark "
            f"({benchmark_value('gross_profit_margin'):.0f}%). Review pricing and ingredient procurement."
        )
    if project.ingredient_cost_ratio > benchmark_value("ingredient_cost_ratio"):
        suggestions.append(
            f"Ingredient cost ratio ({project.ingredient_cost_ratio:.0%}) is above the benchmark "
            f"({benchmark_value('ingredient_cost_ratio'):.0%}). Negotiate bulk purchasing or re-engineer the menu."
        )
    if project.packaging_cost_ratio > benchmark_value("packaging_cost_ratio"):
        suggestions.append(
            f"Packaging cost ratio ({project.packaging_cost_ratio:.0%}) is above the benchmark. "
            "Standardise packaging to reduce cost."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        if rent_ratio > benchmark_value("rent_cost_ratio"):
            suggestions.append(
                f"Rent takes {rent_ratio:.0%} of revenue (benchmark "
                f"{benchmark_value('rent_cost_ratio'):.0%}). Negotiate lease terms or relocate."
            )
        if labor_ratio > benchmark_value("labor_cost_ratio"):
            suggestions.append(
                f"Labor takes {labor_ratio:.0%} of revenue (benchmark "
                f"{benchmark_value('labor_cost_ratio'):.0%}). Optimise staffing schedules."
            )
    if math.isfinite(break_even) and break_even > predicted:
        suggestions.append(
            f"Break-even requires {break_even:.1f} orders/day but the forecast is {predicted:.1f}. "
            "Increase traffic or conversion before opening."
        )
    if ranking:
        top_factor, top_score = ranking[0]
        suggestions.append(
            f"Net profit is most sensitive to '{top_factor}' (a 10% change shifts net margin by "
            f"{top_score:.2f} points). Prioritise managing this factor."
        )
    if not suggestions:
        suggestions.append(
            "All key indicators are within industry benchmarks; proceed to detailed site validation."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on net profit.

    Each factor is raised by 10%; the score is the change in monthly net profit
    as a percentage of baseline monthly revenue (net margin points).

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list[(factor name, float score)] sorted by impact}
    """
    base = _evaluate(project)
    reference = {**base, **(analysis_results or {})}
    base_revenue = base["monthly_revenue"]

    ranking: list[tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        original = getattr(project, attribute)
        changed = replace(project, **{attribute: original * (1.0 + PERTURBATION_RATE)})
        perturbed = _evaluate(changed)
        delta = perturbed["net_profit"] - base["net_profit"]
        score = delta / base_revenue * 100.0 if base_revenue > 0 else 0.0
        ranking.append((label, float(score)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, reference, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
