"""Cost structure analysis, profit forecasting, break-even and sensitivity.

Costs are split into variable costs (ingredients, packaging, commission,
platform fee) and fixed costs (rent, labor, marketing, equipment
depreciation). Tiered rules give ingredient bulk-purchase discounts and
platform fee rebates for high order volumes.
"""

from __future__ import annotations

import math
from typing import Any

from ..core.project_models import Project
from ..core.validation import INDUSTRY_BENCHMARKS
from .prediction_engine import SIMULATION_PARAMS

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.40
DEPRECIATION_MONTHS = 60
SENSITIVITY_STEP = 0.10

# (monthly ingredient spend threshold, discount rate, description), highest first
TIERED_INGREDIENT_RULES: list[tuple[float, float, str]] = [
    (120000.0, 0.06, "Bulk ingredient purchasing tier 2: 6% ingredient discount"),
    (60000.0, 0.03, "Bulk ingredient purchasing tier 1: 3% ingredient discount"),
]
# (daily order threshold, rebate rate on platform fee, description), highest first
TIERED_DELIVERY_RULES: list[tuple[float, float, str]] = [
    (150.0, 0.10, "Delivery subsidy tier 2: 10% platform fee rebate at 150+ orders/day"),
    (100.0, 0.05, "Delivery subsidy tier 1: 5% platform fee rebate at 100+ orders/day"),
]

CATEGORY_PRICE_INDEX: dict[str, float] = {
    "combo": 1.15,
    "drink": 0.60,
    "dessert": 0.80,
    "snack": 0.70,
    "main": 1.00,
    "rice": 1.00,
    "noodle": 1.00,
    "breakfast": 0.85,
}


def _apply_tiered_discounts(base_ingredient_spend: float,
                            daily_orders: float) -> tuple[float, float, list[str]]:
    """Return (ingredient discount rate, platform fee rebate rate, applied rules)."""
    applied: list[str] = []
    ingredient_rate = 0.0
    for threshold, rate, description in TIERED_INGREDIENT_RULES:
        if base_ingredient_spend >= threshold:
            ingredient_rate = rate
            applied.append(description)
            break
    rebate_rate = 0.0
    for threshold, rate, description in TIERED_DELIVERY_RULES:
        if daily_orders >= threshold:
            rebate_rate = rate
            applied.append(description)
            break
    return ingredient_rate, rebate_rate, applied


def compute_financials(*, price: float, daily_orders: float,
                       ingredient_cost_ratio: float, packaging_cost_ratio: float,
                       commission_rate: float, platform_fee_rate: float,
                       monthly_rent: float, monthly_labor_cost: float,
                       monthly_marketing_cost: float,
                       initial_investment: float) -> dict[str, Any]:
    """Compute monthly financials for one scenario (pure function)."""
    daily_orders = max(0.0, float(daily_orders))
    price = max(0.0, float(price))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    base_ingredient = revenue * ingredient_cost_ratio
    ingredient_rate, rebate_rate, applied = _apply_tiered_discounts(base_ingredient, daily_orders)
    ingredient = base_ingredient * (1.0 - ingredient_rate)
    packaging = revenue * packaging_cost_ratio
    commission = revenue * commission_rate
    platform_fee = revenue * platform_fee_rate * (1.0 - rebate_rate)
    variable_total = ingredient + packaging + commission + platform_fee

    depreciation = initial_investment * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    fixed_total = monthly_rent + monthly_labor_cost + monthly_marketing_cost + depreciation

    gross_profit = revenue - ingredient - packaging
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total

    unit_variable_cost = price * (
        ingredient_cost_ratio * (1.0 - ingredient_rate)
        + packaging_cost_ratio
        + commission_rate
        + platform_fee_rate * (1.0 - rebate_rate)
    )
    unit_contribution = price - unit_variable_cost
    contribution_margin_ratio = unit_contribution / price if price > 0 else 0.0

    if unit_contribution > 0:
        break_even_orders = fixed_total / (unit_contribution * DAYS_PER_MONTH)
        break_even_revenue = break_even_orders * DAYS_PER_MONTH * price
    else:
        break_even_orders = math.inf
        break_even_revenue = math.inf

    cash_profit = net_profit + depreciation
    if initial_investment <= 0:
        payback = 0.0
    elif cash_profit > 0:
        payback = initial_investment / cash_profit
    else:
        payback = math.inf

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform_fee,
        "variable_cost_total": variable_total,
        "depreciation": depreciation,
        "monthly_fixed_cost": fixed_total,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "unit_variable_cost": unit_variable_cost,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_margin_ratio,
        "break_even_orders_per_day": break_even_orders,
        "break_even_revenue": break_even_revenue,
        "payback_period_months": payback,
        "ingredient_discount_rate": ingredient_rate,
        "platform_fee_rebate_rate": rebate_rate,
        "applied_tiered_rules": applied,
    }


def _round_value(value: Any) -> Any:
    if isinstance(value, float):
        return value if math.isinf(value) or math.isnan(value) else round(value, 2)
    return value


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Analyze costs, profit, payback and break-even for the forecast orders.

    ``avg_item_price`` in the result is the customer unit price after the
    platform subsidy; ``list_price`` is the store's list price.
    ``payback_period_months`` is ``math.inf`` when the store never pays back.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    subsidy_rate = float(prediction_results.get("subsidy_rate", SIMULATION_PARAMS["subsidy_rate"]))
    unit_price = project.avg_item_price * (1.0 - subsidy_rate)

    fin = compute_financials(
        price=unit_price,
        daily_orders=orders,
        ingredient_cost_ratio=project.ingredient_cost_ratio,
        packaging_cost_ratio=project.packaging_cost_ratio,
        commission_rate=project.commission_rate,
        platform_fee_rate=project.platform_fee_rate,
        monthly_rent=project.monthly_rent,
        monthly_labor_cost=project.monthly_labor_cost,
        monthly_marketing_cost=project.monthly_marketing_cost,
        initial_investment=project.initial_investment,
    )

    result: dict[str, Any] = {key: _round_value(value) for key, value in fin.items()}
    result.update({
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(unit_price, 2),
        "list_price": round(project.avg_item_price, 2),
        "subsidy_rate": subsidy_rate,
        "gross_profit_margin": round(fin["gross_profit_margin"], 4),
        "net_profit": round(fin["net_profit"], 2),
        "payback_period_months": (fin["payback_period_months"]
                                  if math.isinf(fin["payback_period_months"])
                                  else round(fin["payback_period_months"], 2)),
        "pays_back": not math.isinf(fin["payback_period_months"]),
    })
    return result


def contribution_by_category(project: Project, analysis_results: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Unit contribution and contribution margin per product category."""
    base_price = float(analysis_results["avg_item_price"])
    variable_ratio = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    report: dict[str, dict[str, float]] = {}
    for name, share in project.categories.items():
        index = 1.0
        key = name.strip().lower()
        for keyword, value in CATEGORY_PRICE_INDEX.items():
            if keyword in key:
                index = value
                break
        price = base_price * index
        contribution = price * (1.0 - variable_ratio)
        report[name] = {
            "share": round(share, 4),
            "unit_price": round(price, 2),
            "unit_contribution": round(contribution, 2),
            "contribution_margin_ratio": round((1.0 - variable_ratio), 4),
        }
    return report


def _scenario_net_profit(project: Project, unit_price: float, daily_orders: float,
                         ingredient_ratio: float, packaging_ratio: float,
                         commission_rate: float, platform_fee_rate: float,
                         rent: float, labor: float, marketing: float) -> float:
    return compute_financials(
        price=unit_price,
        daily_orders=daily_orders,
        ingredient_cost_ratio=ingredient_ratio,
        packaging_cost_ratio=packaging_ratio,
        commission_rate=commission_rate,
        platform_fee_rate=platform_fee_rate,
        monthly_rent=rent,
        monthly_labor_cost=labor,
        monthly_marketing_cost=marketing,
        initial_investment=project.initial_investment,
    )["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank factors by their impact on monthly net profit and give suggestions.

    Each factor is moved by +/-10%; the impact is half the net profit swing.
    """
    base = {
        "daily_orders": float(analysis_results["predicted_daily_orders"]),
        "unit_price": float(analysis_results["avg_item_price"]),
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
    }
    labels = {
        "daily_orders": "Average daily orders",
        "unit_price": "Customer unit price",
        "ingredient_cost_ratio": "Ingredient cost ratio",
        "packaging_cost_ratio": "Packaging cost ratio",
        "commission_rate": "Commission rate",
        "platform_fee_rate": "Platform fee rate",
        "monthly_rent": "Monthly rent",
        "monthly_labor_cost": "Monthly labor cost",
        "monthly_marketing_cost": "Monthly marketing cost",
    }

    def net_for(values: dict[str, float]) -> float:
        return _scenario_net_profit(
            project, values["unit_price"], values["daily_orders"],
            values["ingredient_cost_ratio"], values["packaging_cost_ratio"],
            values["commission_rate"], values["platform_fee_rate"],
            values["monthly_rent"], values["monthly_labor_cost"],
            values["monthly_marketing_cost"],
        )

    ranking: list[tuple[str, float]] = []
    for key, label in labels.items():
        low = dict(base)
        high = dict(base)
        low[key] = base[key] * (1.0 - SENSITIVITY_STEP)
        high[key] = base[key] * (1.0 + SENSITIVITY_STEP)
        impact = abs(net_for(high) - net_for(low)) / 2.0
        ranking.append((label, round(impact, 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions: list[str] = []
    net = float(analysis_results["net_profit"])
    orders = float(analysis_results["predicted_daily_orders"])
    break_even = analysis_results.get("break_even_orders_per_day", math.inf)
    revenue = float(analysis_results.get("monthly_revenue", 0.0))

    if net < 0:
        if not math.isinf(break_even):
            suggestions.append(
                f"Net profit is negative ({net:,.0f} per month). Break-even requires "
                f"{break_even:.1f} orders/day versus {orders:.1f} forecast; "
                "improve traffic, conversion or cost structure.")
        else:
            suggestions.append("Unit contribution is not positive; pricing or variable "
                               "cost structure must be revised before the store can break even.")
    else:
        suggestions.append(f"Net profit is positive ({net:,.0f} per month); the store "
                           "covers its fixed costs at the forecast volume.")

    payback = analysis_results.get("payback_period_months", math.inf)
    if math.isinf(payback):
        suggestions.append("The store does not pay back its initial investment under current assumptions.")
    elif payback > 24:
        suggestions.append(f"Payback period of {payback:.1f} months is long; consider "
                           "reducing initial investment or raising order volume.")

    ingredient_bench = INDUSTRY_BENCHMARKS["ingredient_cost_ratio"].benchmark_value
    if project.ingredient_cost_ratio > ingredient_bench:
        suggestions.append(f"Ingredient cost ratio ({project.ingredient_cost_ratio:.1%}) exceeds "
                           f"the benchmark ({ingredient_bench:.1%}); negotiate bulk purchasing.")

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        rent_bench = INDUSTRY_BENCHMARKS["rent_cost_ratio"].benchmark_value
        if rent_ratio > rent_bench:
            suggestions.append(f"Rent accounts for {rent_ratio:.1%} of revenue, above the "
                               f"{rent_bench:.0%} benchmark; review the lease terms.")
        labor_ratio = project.monthly_labor_cost / revenue
        labor_bench = INDUSTRY_BENCHMARKS["labor_cost_ratio"].benchmark_value
        if labor_ratio > labor_bench:
            suggestions.append(f"Labor accounts for {labor_ratio:.1%} of revenue, above the "
                               f"{labor_bench:.0%} benchmark; optimize staffing schedules.")

    if ranking:
        top_label, top_impact = ranking[0]
        suggestions.append(f"Most sensitive factor: {top_label} (impact {top_impact:,.0f} "
                           "per month for a 10% change); prioritize managing it.")

    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
