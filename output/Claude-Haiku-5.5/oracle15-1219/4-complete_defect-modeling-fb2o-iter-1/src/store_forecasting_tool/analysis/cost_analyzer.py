"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Dict, List, Sequence, Tuple

from ..core.validation import BENCHMARKS, check_benchmark

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# (minimum daily orders, ingredient discount) - bulk purchasing tiers
BULK_PURCHASE_TIERS: Tuple[Tuple[float, float], ...] = ((600.0, 0.08), (300.0, 0.05), (0.0, 0.0))
# (minimum daily orders, platform fee rebate) - delivery subsidy tiers
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((600.0, 0.01), (0.0, 0.0))

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Daily orders", "__orders__"),
    ("Average item price", "avg_item_price"),
    ("Platform subsidy rate", "subsidy_rate"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
)

SCENARIO_MULTIPLIERS: Tuple[float, ...] = (0.5, 0.75, 1.0, 1.25, 1.5)


def _tier_value(orders: float, tiers: Sequence[Tuple[float, float]]) -> float:
    for threshold, value in tiers:
        if orders >= threshold:
            return value
    return 0.0


def describe_payback(months: float) -> str:
    """Human-readable payback period."""
    if math.isinf(months):
        return "not recovered"
    return f"{months:.1f} months"


def compute_cost_structure(project, daily_orders: float) -> Dict[str, float]:
    """Compute fixed/variable cost structure, margins and break-even for a daily order volume."""
    orders = max(0.0, float(daily_orders))
    subsidy = float(project.subsidy_rate)
    unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    ingredient_discount = _tier_value(orders, BULK_PURCHASE_TIERS)
    platform_rebate = _tier_value(orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = max(0.0, float(project.platform_fee_rate) - platform_rebate)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price
    monthly_variable = monthly_revenue * variable_ratio
    gross_profit_margin = 1.0 - ingredient_ratio - packaging_ratio
    monthly_gross_profit = monthly_revenue * gross_profit_margin

    depreciation = max(0.0, float(project.initial_investment)) / DEPRECIATION_MONTHS
    monthly_fixed = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
        + depreciation
    )
    monthly_net_profit = monthly_revenue - monthly_variable - monthly_fixed

    contribution_per_order = unit_price * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        break_even_daily_orders = monthly_fixed / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_daily_orders = float("inf")
    if variable_ratio < 1.0:
        break_even_revenue = monthly_fixed / (1.0 - variable_ratio)
    else:
        break_even_revenue = float("inf")

    return {
        "daily_orders": orders,
        "customer_unit_price": unit_price,
        "ingredient_discount": ingredient_discount,
        "platform_fee_rebate": platform_rebate,
        "ingredient_cost_ratio": ingredient_ratio,
        "variable_cost_ratio": variable_ratio,
        "gross_profit_margin": gross_profit_margin,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_variable_cost": monthly_variable,
        "monthly_depreciation": depreciation,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_net_profit": monthly_net_profit,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily_orders,
        "break_even_monthly_revenue": break_even_revenue,
    }


def _payback_months(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit > 0:
        return investment / net_profit
    return float("inf")


def _orders_from(results: Dict) -> float:
    if "predicted_daily_orders" in results:
        return float(results["predicted_daily_orders"])
    return float(results.get("average_daily_orders", 0.0))


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Combine order forecasts with the cost structure to produce profit KPIs."""
    orders = float(prediction_results.get("average_daily_orders", prediction_results.get("predicted_daily_orders", 0.0)))
    cost = compute_cost_structure(project, orders)
    net_profit = cost["monthly_net_profit"]
    payback = _payback_months(float(project.initial_investment), net_profit)

    result = {
        "predicted_daily_orders": orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": cost["customer_unit_price"],
        "gross_profit_margin": cost["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": cost["monthly_revenue"],
        "monthly_gross_profit": cost["monthly_gross_profit"],
        "monthly_variable_cost": cost["monthly_variable_cost"],
        "monthly_fixed_cost": cost["monthly_fixed_cost"],
        "variable_cost_ratio": cost["variable_cost_ratio"],
        "contribution_per_order": cost["contribution_per_order"],
        "break_even_daily_orders": cost["break_even_daily_orders"],
        "break_even_monthly_revenue": cost["break_even_monthly_revenue"],
        "ingredient_discount": cost["ingredient_discount"],
        "platform_fee_rebate": cost["platform_fee_rebate"],
        "subsidy_rate": float(project.subsidy_rate),
        "price_elasticity_coefficient": float(project.price_elasticity_coefficient),
        "category_influence_factor": float(project.category_influence_factor),
    }
    return result


def break_even_scenarios(project, base_orders: float, multipliers: Sequence[float] = SCENARIO_MULTIPLIERS) -> List[Dict]:
    """Profit outcomes for different order volume scenarios."""
    rows = []
    for multiplier in multipliers:
        orders = float(base_orders) * multiplier
        cost = compute_cost_structure(project, orders)
        rows.append(
            {
                "scenario": f"{multiplier * 100:.0f}% of predicted volume",
                "daily_orders": orders,
                "monthly_revenue": cost["monthly_revenue"],
                "monthly_net_profit": cost["monthly_net_profit"],
                "profitable": cost["monthly_net_profit"] > 0,
            }
        )
    return rows


def _net_profit_with_factor(project, orders: float, attribute: str, scale: float) -> float:
    clone = copy.copy(project)
    if attribute == "__orders__":
        scaled_orders = orders * scale
    else:
        scaled_orders = orders
        setattr(clone, attribute, float(getattr(project, attribute)) * scale)
    return compute_cost_structure(clone, scaled_orders)["monthly_net_profit"]


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """One-at-a-time sensitivity of monthly net profit to a +/-10% change in each factor.

    Returns suggestions and a list of (factor name, net profit swing) pairs
    ordered from the most to the least influential factor.
    """
    orders = _orders_from(analysis_results)

    sensitivity: List[Tuple[str, float]] = []
    for label, attribute in SENSITIVITY_FACTORS:
        low = _net_profit_with_factor(project, orders, attribute, 0.9)
        high = _net_profit_with_factor(project, orders, attribute, 1.1)
        sensitivity.append((label, float(high - low)))
    sensitivity.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, orders, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(project, results: Dict, orders: float, sensitivity: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net_profit = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", float("inf")))
    margin = float(results.get("gross_profit_margin", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))

    if net_profit <= 0:
        suggestions.append(
            "Monthly net profit is negative: raise order volume, improve the average item price "
            "or reduce fixed costs (rent, labor, marketing)."
        )
    payback_bench = BENCHMARKS["payback_period_months"]
    if math.isinf(payback) or payback > payback_bench.max_value:
        suggestions.append(
            f"Payback period is {describe_payback(payback)}, above the {payback_bench.max_value:g}-month "
            f"benchmark: review the initial investment and the profit ramp-up plan."
        )
    gross_bench = BENCHMARKS["gross_profit_margin"]
    if margin < gross_bench.min_value:
        suggestions.append(
            f"Gross profit margin {margin:.1%} is below the {gross_bench.min_value:.0%} benchmark: "
            f"negotiate ingredient prices or adjust the menu pricing."
        )
    if not math.isinf(break_even) and orders < break_even:
        suggestions.append(
            f"Predicted volume ({orders:.1f} orders/day) is below break-even "
            f"({break_even:.1f} orders/day)."
        )
    for metric, value in (
        ("conversion_rate", project.conversion_rate),
        ("ingredient_cost_ratio", project.ingredient_cost_ratio),
        ("packaging_cost_ratio", project.packaging_cost_ratio),
        ("commission_rate", project.commission_rate),
        ("platform_fee_rate", project.platform_fee_rate),
    ):
        message = check_benchmark(metric, value)
        if message:
            suggestions.append(message)
    if sensitivity and sensitivity[0][1] != 0:
        top_name, top_value = sensitivity[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} (net profit swing {abs(top_value):,.0f} for a 20% change). "
            f"Prioritise managing it."
        )
    if not suggestions:
        suggestions.append("All key metrics are within benchmark ranges; the project looks feasible.")
    return suggestions
