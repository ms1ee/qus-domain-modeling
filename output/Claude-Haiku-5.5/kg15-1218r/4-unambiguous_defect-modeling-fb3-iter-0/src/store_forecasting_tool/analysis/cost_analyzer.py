"""Cost structure, profit, break-even and sensitivity analysis.

Monetary results are per month unless stated otherwise. Gross profit margin is
expressed in percent. Payback period is in months; a store that never pays back
is reported as ``float("inf")``.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS, benchmark_value
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5

# Tiered cost rules: (monthly order threshold, rate).
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (9000.0, 0.08),
    (6000.0, 0.05),
    (3000.0, 0.02),
)
PLATFORM_FEE_TIERS: Tuple[Tuple[float, float], ...] = ((6000.0, 0.01),)

BREAK_EVEN_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
SENSITIVITY_DELTA = 0.10
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Average item price", "avg_item_price"),
    ("Daily customer traffic", "daily_customers"),
    ("In-store conversion rate", "conversion_rate"),
    ("Platform subsidy rate", "platform_subsidy_rate"),
    ("Price elasticity coefficient", "price_elasticity"),
    ("Category influence factor", "category_influence"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
)

# Relative price index of product categories (keyword match, default 1.0).
CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "drink": 0.5,
    "beverage": 0.5,
    "dessert": 0.7,
    "snack": 0.8,
    "side": 0.8,
    "rice": 1.1,
    "noodle": 1.1,
    "main": 1.2,
    "meal": 1.2,
    "set": 1.3,
}


def _tier_rate(value: float, tiers: Sequence[Tuple[float, float]]) -> float:
    for threshold, rate in sorted(tiers, key=lambda t: t[0], reverse=True):
        if value >= threshold:
            return rate
    return 0.0


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _category_price_index(name: str) -> float:
    lowered = name.lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lowered:
            return index
    return 1.0


def build_break_even_scenarios(results: Dict[str, Any]) -> List[Dict[str, float]]:
    """Build monthly revenue/cost/profit scenarios across order volumes.

    Each scenario has keys: order_volume (average daily orders), total_revenue,
    total_cost, profit (monthly). The break-even point is included when finite.
    """
    base_volume = float(results.get("predicted_daily_orders", 0.0))
    points = {round(base_volume * m, 2) for m in BREAK_EVEN_MULTIPLIERS}
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    if math.isfinite(break_even):
        points.add(round(break_even, 2))

    price = float(results.get("avg_item_price", 0.0))
    unit_variable = float(results.get("unit_variable_cost", 0.0))
    fixed = float(results.get("monthly_fixed_cost", 0.0))

    scenarios: List[Dict[str, float]] = []
    for volume in sorted(points):
        monthly_orders = volume * DAYS_PER_MONTH
        revenue = price * monthly_orders
        cost = fixed + unit_variable * monthly_orders
        scenarios.append(
            {
                "order_volume": volume,
                "total_revenue": revenue,
                "total_cost": cost,
                "profit": revenue - cost,
            }
        )
    return scenarios


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, margins, net profit, payback and break-even.

    Keys: predicted_daily_orders, avg_item_price, gross_profit_margin, net_profit,
    payback_period_months, plus supporting cost, break-even and scenario details.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["adjusted_unit_price"])
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ingredient_discount = _tier_rate(monthly_orders, INGREDIENT_BULK_TIERS)
    fee_reduction = _tier_rate(monthly_orders, PLATFORM_FEE_TIERS)
    effective_ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    effective_platform_fee = max(0.0, float(project.platform_fee_rate) - fee_reduction)

    unit_cost_breakdown = {
        "ingredient": price * effective_ingredient_ratio,
        "packaging": price * float(project.packaging_cost_ratio),
        "commission": price * float(project.commission_rate),
        "platform_fee": price * effective_platform_fee,
    }
    unit_variable = sum(unit_cost_breakdown.values())
    unit_contribution = price - unit_variable

    monthly_revenue = price * monthly_orders
    monthly_variable = unit_variable * monthly_orders
    monthly_gross_profit = monthly_revenue - monthly_variable
    gross_profit_margin = _safe_div(monthly_gross_profit, monthly_revenue) * 100.0

    monthly_depreciation = float(project.initial_investment) / (DEPRECIATION_YEARS * 12)
    fixed_cost_breakdown = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": monthly_depreciation,
    }
    monthly_fixed = sum(fixed_cost_breakdown.values())
    net_profit = monthly_gross_profit - monthly_fixed

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = float("inf")

    if unit_contribution > 0:
        break_even_daily = monthly_fixed / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_daily = float("inf")

    var_rate = _safe_div(unit_variable, price)
    category_contribution = {
        name: round(price * _category_price_index(name) * (1.0 - var_rate), 2)
        for name in project.categories
    }

    results: Dict[str, Any] = {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_fixed_cost": monthly_fixed,
        "fixed_cost_breakdown": fixed_cost_breakdown,
        "unit_variable_cost": unit_variable,
        "unit_contribution": unit_contribution,
        "unit_cost_breakdown": unit_cost_breakdown,
        "category_unit_contribution": category_contribution,
        "ingredient_discount_rate": ingredient_discount,
        "effective_ingredient_cost_ratio": effective_ingredient_ratio,
        "effective_platform_fee_rate": effective_platform_fee,
        "break_even_daily_orders": break_even_daily,
    }
    results["break_even_scenarios"] = build_break_even_scenarios(results)
    return results


def _net_profit_with(project: Project, attribute: str, value: float) -> float:
    modified = replace(project, **{attribute: value})
    prediction = predict_daily_orders(modified)
    return float(analyze_costs_and_profits(modified, prediction)["net_profit"])


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    ranking: Sequence[Tuple[str, float]],
) -> List[str]:
    """Rank data-driven improvement areas and return a number that fits the findings."""
    issues: List[Tuple[int, str]] = []
    price = float(results["avg_item_price"])
    revenue = float(results["monthly_revenue"])
    monthly_orders = float(results["monthly_orders"])
    net = float(results["net_profit"])
    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])

    def share(amount: float) -> float:
        return amount / revenue if revenue > 0 else float("inf")

    if net <= 0:
        target = f"{break_even:.0f}" if math.isfinite(break_even) else "a higher level"
        issues.append(
            (
                1,
                f"The store is loss-making at forecast volume (monthly net profit {net:,.0f}). "
                f"Raise average daily orders toward {target} or reduce fixed costs.",
            )
        )

    payback = float(results["payback_period_months"])
    max_payback = benchmark_value("payback_months_max")
    if not math.isfinite(payback) or payback > max_payback:
        shown = f"{payback:.1f} months" if math.isfinite(payback) else "not recovered"
        issues.append(
            (
                2,
                f"Payback period ({shown}) exceeds the {max_payback:.0f}-month benchmark. "
                "Review the investment scale or accelerate the volume ramp-up.",
            )
        )

    min_conversion = benchmark_value("conversion_rate_min")
    if float(project.conversion_rate) < min_conversion:
        issues.append(
            (
                2,
                f"In-store conversion ({float(project.conversion_rate):.1%}) is below the "
                f"{min_conversion:.0%} benchmark. Improve storefront display, combo offers and "
                "menu presentation.",
            )
        )

    ingredient_ref = benchmark_value("ingredient_cost_ratio")
    effective_ingredient = float(results["effective_ingredient_cost_ratio"])
    if effective_ingredient > ingredient_ref:
        issues.append(
            (
                3,
                f"Ingredient cost ratio ({effective_ingredient:.1%}) exceeds the {ingredient_ref:.0%} "
                "benchmark. Renegotiate supplier contracts, standardize portions and engineer the menu.",
            )
        )

    channel_ratio = _safe_div(
        float(results["unit_cost_breakdown"]["commission"]) + float(results["unit_cost_breakdown"]["platform_fee"]),
        price,
    )
    channel_ref = benchmark_value("channel_cost_ratio")
    if channel_ratio > channel_ref:
        issues.append(
            (
                4,
                f"Delivery commission and platform fees take {channel_ratio:.1%} of price, above the "
                f"{channel_ref:.0%} benchmark. Shift demand to self-owned channels and membership offers.",
            )
        )

    rent_share = share(float(project.monthly_rent))
    rent_ref = benchmark_value("rent_to_revenue")
    if rent_share > rent_ref:
        issues.append(
            (
                3,
                f"Rent is {rent_share:.1%} of revenue (benchmark {rent_ref:.0%}). Renegotiate the lease "
                "or review site selection.",
            )
        )

    labor_share = share(float(project.monthly_labor_cost))
    labor_ref = benchmark_value("labor_to_revenue")
    if labor_share > labor_ref:
        issues.append(
            (
                4,
                f"Labor is {labor_share:.1%} of revenue (benchmark {labor_ref:.0%}). Optimize shift "
                "scheduling and peak-hour staffing.",
            )
        )

    marketing_share = share(float(project.monthly_marketing_cost))
    marketing_ref = benchmark_value("marketing_to_revenue")
    if marketing_share > marketing_ref:
        issues.append(
            (
                5,
                f"Marketing is {marketing_share:.1%} of revenue (benchmark {marketing_ref:.0%}). "
                "Focus spend on channels with measurable order conversion.",
            )
        )

    packaging_ref = benchmark_value("packaging_cost_ratio")
    if float(project.packaging_cost_ratio) > packaging_ref:
        issues.append(
            (
                6,
                f"Packaging cost ratio ({float(project.packaging_cost_ratio):.1%}) exceeds the "
                f"{packaging_ref:.0%} benchmark. Switch to lower-cost packaging or bulk purchasing.",
            )
        )

    margin_min = benchmark_value("gross_margin_min")
    margin = float(results["gross_profit_margin"])
    if margin < margin_min:
        issues.append(
            (
                3,
                f"Gross profit margin ({margin:.1f}%) is below the {margin_min:.0f}% benchmark. "
                "Review pricing, subsidy depth and high-cost menu items.",
            )
        )

    if ranking and ranking[0][1] > 0:
        issues.append(
            (
                5,
                f"The most profit-sensitive factor is '{ranking[0][0]}'. Monitor and manage it closely.",
            )
        )

    if predicted <= 0:
        issues.append((1, "Forecast daily orders are zero. Check traffic, exposure and conversion inputs."))

    if not issues:
        return ["Cost structure is within benchmarks; focus on growing order volume and conversion."]

    issues.sort(key=lambda item: item[0])
    count = min(5, max(1, len(issues)))
    return [text for _, text in issues[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by net profit sensitivity and generate improvement suggestions.

    Each factor is moved by +/-10% and the swing in monthly net profit is measured.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list[(factor name, swing in net profit)] sorted descending}
    """
    ranking: List[Tuple[str, float]] = []
    for label, attribute in SENSITIVITY_FACTORS:
        base = float(getattr(project, attribute))
        up = _net_profit_with(project, attribute, base * (1.0 + SENSITIVITY_DELTA))
        down = _net_profit_with(project, attribute, base * (1.0 - SENSITIVITY_DELTA))
        ranking.append((label, round(float(abs(up - down)), 2)))
    ranking.sort(key=lambda item: (-item[1], item[0]))
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
