"""Cost structure, contribution margin, profit, payback and break-even analysis,
plus sensitivity analysis and suggestions."""
from __future__ import annotations

import dataclasses
import math

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0          # sentinel used when the store never pays back
SENSITIVITY_STEP = 0.10
BENCHMARK_PAYBACK_MONTHS = 36.0
BENCHMARK_GROSS_MARGIN = 0.55
BENCHMARK_RENT_SHARE = 0.15
BENCHMARK_LABOR_SHARE = 0.30

# (monthly order threshold, ingredient discount) - bulk purchasing tiers, highest first
INGREDIENT_DISCOUNT_TIERS = ((4500.0, 0.10), (3000.0, 0.06), (1500.0, 0.03))
# (monthly order threshold, delivery subsidy rebate on revenue)
DELIVERY_SUBSIDY_TIERS = ((3000.0, 0.02),)

CATEGORY_PRICE_KEYWORDS = (
    ("set", 1.3),
    ("main", 1.2),
    ("staple", 0.9),
    ("side", 0.8),
    ("dessert", 0.7),
    ("drink", 0.6),
    ("beverage", 0.6),
)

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
)

SCENARIO_FACTORS = tuple(round(0.5 + 0.1 * i, 2) for i in range(11))  # 0.5 ... 1.5


def _ingredient_discount(monthly_orders: float) -> float:
    for threshold, discount in INGREDIENT_DISCOUNT_TIERS:
        if monthly_orders >= threshold:
            return discount
    return 0.0


def _delivery_rebate_rate(monthly_orders: float) -> float:
    for threshold, rate in DELIVERY_SUBSIDY_TIERS:
        if monthly_orders >= threshold:
            return rate
    return 0.0


def _category_price_index(name: str) -> float:
    lower = name.lower()
    for keyword, index in CATEGORY_PRICE_KEYWORDS:
        if keyword in lower:
            return index
    return 1.0


def _evaluate(project: Project, store_price: float, orders_per_day: float) -> dict:
    """Monthly economics for a given daily order volume."""
    monthly_orders = orders_per_day * DAYS_PER_MONTH
    discount = _ingredient_discount(monthly_orders)
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - discount)
    packaging_rate = project.packaging_cost_ratio
    commission_total = project.commission_rate + project.platform_fee_rate

    variable_cost_per_order = store_price * (ingredient_rate + packaging_rate + commission_total)
    contribution_per_order = store_price - variable_cost_per_order
    monthly_revenue = monthly_orders * store_price
    monthly_variable_costs = monthly_orders * variable_cost_per_order

    rebate_rate = _delivery_rebate_rate(monthly_orders)
    delivery_rebate = monthly_revenue * rebate_rate

    fixed_costs = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    fixed_total = sum(fixed_costs.values())

    monthly_profit = monthly_orders * contribution_per_order - fixed_total + delivery_rebate

    cogs = monthly_orders * store_price * (ingredient_rate + packaging_rate)
    gross_margin = (monthly_revenue - cogs) / monthly_revenue if monthly_revenue > 0 else 0.0

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_discount": discount,
        "ingredient_cost_rate": ingredient_rate,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_per_order": contribution_per_order,
        "monthly_variable_costs": monthly_variable_costs,
        "fixed_costs": fixed_costs,
        "fixed_costs_total": fixed_total,
        "delivery_rebate": delivery_rebate,
        "monthly_profit": monthly_profit,
        "gross_profit_margin": gross_margin,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze cost structure, contribution, profit, payback and break-even."""
    orders = float(prediction_results["predicted_daily_orders"])
    store_price = float(prediction_results.get("store_unit_revenue", project.avg_item_price))

    base = _evaluate(project, store_price, orders)
    profit = base["monthly_profit"]

    if project.initial_investment <= 0:
        payback = 0.0
    elif profit > 0:
        payback = min(project.initial_investment / profit, NEVER_PAYBACK_MONTHS)
    else:
        payback = NEVER_PAYBACK_MONTHS

    contribution = base["contribution_per_order"]
    if contribution > 0:
        break_even_orders = base["fixed_costs_total"] / (contribution * DAYS_PER_MONTH)
    else:
        break_even_orders = float("inf")

    scenarios = []
    for factor in SCENARIO_FACTORS:
        scenario_orders = orders * factor
        scenario = _evaluate(project, store_price, scenario_orders)
        scenarios.append((round(scenario_orders, 2), round(scenario["monthly_profit"], 2)))

    # Unit contribution by category: price index weighted so that the ratio-weighted
    # average equals the overall contribution per order.
    category_contribution = {}
    weighted_sum = sum(float(r) * _category_price_index(c) for c, r in project.categories.items())
    for cat, ratio in project.categories.items():
        index = _category_price_index(cat)
        if weighted_sum > 0:
            unit = contribution * index / weighted_sum
        else:
            unit = contribution
        category_contribution[cat] = round(unit, 2)

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": project.avg_item_price,
        "customer_unit_price": prediction_results.get("customer_unit_price", project.avg_item_price),
        "store_unit_revenue": round(store_price, 2),
        "gross_profit_margin": round(base["gross_profit_margin"], 4),
        "net_profit": round(profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(base["monthly_revenue"], 2),
        "variable_cost_per_order": round(base["variable_cost_per_order"], 2),
        "contribution_per_order": round(contribution, 2),
        "monthly_variable_costs": round(base["monthly_variable_costs"], 2),
        "fixed_costs": {k: round(v, 2) for k, v in base["fixed_costs"].items()},
        "fixed_costs_total": round(base["fixed_costs_total"], 2),
        "ingredient_discount": base["ingredient_discount"],
        "delivery_rebate": round(base["delivery_rebate"], 2),
        "break_even_orders_per_day": round(break_even_orders, 2) if math.isfinite(break_even_orders) else float("inf"),
        "break_even_scenarios": scenarios,
        "category_contribution": category_contribution,
        "prediction_parameters": dict(prediction_results.get("parameters", {})),
    }


def _net_profit_with(project: Project, params: dict) -> float:
    prediction = predict_daily_orders(project, **params)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def _build_suggestions(project: Project, results: dict, ranking: list) -> list:
    suggestions = []
    profit = results["net_profit"]
    payback = results["payback_period_months"]
    orders = results["predicted_daily_orders"]
    break_even = results["break_even_orders_per_day"]
    margin = results["gross_profit_margin"]
    revenue = results["monthly_revenue"]
    monthly_orders = orders * DAYS_PER_MONTH

    if profit <= 0:
        suggestions.append(
            "Monthly net profit is negative under current assumptions; raise the average item price or "
            "daily order volume, or reduce rent and labor costs."
        )
    elif payback > BENCHMARK_PAYBACK_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds {BENCHMARK_PAYBACK_MONTHS:.0f} months; "
            "review the initial investment or improve the operating margin."
        )

    if math.isfinite(break_even) and orders > 0 and orders < break_even * 1.2:
        suggestions.append(
            "Safety margin over break-even is below 20%; order volume is vulnerable to demand shocks."
        )

    if margin < BENCHMARK_GROSS_MARGIN:
        suggestions.append(
            f"Gross profit margin of {margin:.1%} is below the {BENCHMARK_GROSS_MARGIN:.0%} benchmark; "
            "review ingredient purchasing and menu pricing."
        )

    if project.ingredient_cost_ratio > 0.38:
        suggestions.append("Ingredient cost ratio is above the 38% industry benchmark; renegotiate supplier contracts.")

    if revenue > 0:
        rent_share = results["fixed_costs"]["rent"] / revenue
        labor_share = results["fixed_costs"]["labor"] / revenue
        if rent_share > BENCHMARK_RENT_SHARE:
            suggestions.append(
                f"Rent accounts for {rent_share:.1%} of revenue (benchmark {BENCHMARK_RENT_SHARE:.0%}); "
                "consider a lower-rent location or a lease renegotiation."
            )
        if labor_share > BENCHMARK_LABOR_SHARE:
            suggestions.append(
                f"Labor accounts for {labor_share:.1%} of revenue (benchmark {BENCHMARK_LABOR_SHARE:.0%}); "
                "optimize shift scheduling."
            )

    for threshold, discount in INGREDIENT_DISCOUNT_TIERS:
        if monthly_orders < threshold:
            suggestions.append(
                f"Reaching {threshold:,.0f} monthly orders unlocks a {discount:.0%} ingredient bulk discount."
            )
            break

    for threshold, rate in DELIVERY_SUBSIDY_TIERS:
        if monthly_orders < threshold:
            suggestions.append(
                f"Reaching {threshold:,.0f} monthly orders unlocks a {rate:.0%} delivery subsidy rebate."
            )
            break

    if ranking:
        top_name, top_change = ranking[0]
        suggestions.append(
            f"'{top_name}' is the most sensitive factor ({top_change:+.2f}% net profit change for a "
            f"{SENSITIVITY_STEP:.0%} increase); prioritize managing it."
        )

    if not suggestions:
        suggestions.append("Current parameters are within benchmark ranges; maintain operations and monitor monthly.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and produce suggestions."""
    params = dict(analysis_results.get("prediction_parameters", {}))
    base_profit = float(analysis_results["net_profit"])
    denominator = abs(base_profit) if base_profit != 0 else 1.0

    impacts = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        changed = dataclasses.replace(project, **{factor: original * (1.0 + SENSITIVITY_STEP)})
        new_profit = _net_profit_with(changed, params)
        change_pct = (new_profit - base_profit) / denominator * 100.0
        impacts.append((factor, round(change_pct, 2)))

    ranking = sorted(impacts, key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
