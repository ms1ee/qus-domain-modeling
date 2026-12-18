"""Cost structure analysis, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
MONTHS_PER_YEAR = 12
DEPRECIATION_MONTHS = 36
# Tiered ingredient discount for bulk purchasing: (monthly revenue threshold, discount), highest first.
INGREDIENT_BULK_TIERS: List[Tuple[float, float]] = [
    (300000.0, 0.06),
    (150000.0, 0.03),
    (0.0, 0.0),
]
# Delivery/platform subsidy tier: platform fee reduced once monthly revenue reaches the threshold.
PLATFORM_REBATE_THRESHOLD = 200000.0
PLATFORM_REBATE_RATE = 0.005
SEARCH_CEILING_ORDERS = 100000.0
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5
SENSITIVITY_FIELDS: List[Tuple[str, str]] = [
    ("average item price", "avg_item_price"),
    ("daily customers", "daily_customers"),
    ("conversion rate", "conversion_rate"),
    ("ingredient cost ratio", "ingredient_cost_ratio"),
    ("packaging cost ratio", "packaging_cost_ratio"),
    ("monthly rent", "monthly_rent"),
    ("monthly labor cost", "monthly_labor_cost"),
    ("monthly marketing cost", "monthly_marketing_cost"),
    ("commission rate", "commission_rate"),
    ("platform fee rate", "platform_fee_rate"),
    ("platform subsidy rate", "platform_subsidy_rate"),
    ("initial investment", "initial_investment"),
]


def _ingredient_discount(monthly_revenue: float) -> float:
    for threshold, discount in INGREDIENT_BULK_TIERS:
        if monthly_revenue >= threshold:
            return discount
    return 0.0


def monthly_cost_breakdown(project: Project, daily_orders: float, avg_price: float) -> Dict[str, float]:
    """Monthly revenue, fixed/variable costs and profit at a given daily order volume."""
    monthly_orders = max(float(daily_orders), 0.0) * DAYS_PER_MONTH
    revenue = monthly_orders * float(avg_price)

    discount = _ingredient_discount(revenue)
    rebate = PLATFORM_REBATE_RATE if revenue >= PLATFORM_REBATE_THRESHOLD else 0.0

    ingredient = revenue * project.ingredient_cost_ratio * (1 - discount)
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform_fee = revenue * max(project.platform_fee_rate - rebate, 0.0)
    variable_total = ingredient + packaging + commission + platform_fee

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_total = rent + labor + marketing + depreciation

    total_cost = variable_total + fixed_total
    gross_profit = revenue - ingredient - packaging
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform_fee,
        "depreciation": depreciation,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "variable_total": variable_total,
        "fixed_total": fixed_total,
        "total_cost": total_cost,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": revenue - total_cost,
        "ingredient_discount": discount,
        "platform_rebate": rebate,
    }


def _net_profit_at(project: Project, daily_orders: float, price: float) -> float:
    return monthly_cost_breakdown(project, daily_orders, price)["net_profit"]


def _break_even_daily_orders(project: Project, price: float) -> float:
    """Smallest daily order volume with non-negative net profit (bisection).

    Returns math.inf when the store never breaks even within the search range.
    """
    if _net_profit_at(project, 0.0, price) >= 0:
        return 0.0
    if _net_profit_at(project, SEARCH_CEILING_ORDERS, price) < 0:
        return math.inf
    low, high = 0.0, SEARCH_CEILING_ORDERS
    for _ in range(100):
        mid = (low + high) / 2
        if _net_profit_at(project, mid, price) >= 0:
            high = mid
        else:
            low = mid
    return high


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly profitability KPIs, break-even and contribution margins.

    No returned value is None; a store that never pays back reports
    payback_period_months = math.inf.
    """
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    default_price = float(project.avg_item_price) * (1 - float(project.platform_subsidy_rate))
    price = float(prediction_results.get("effective_price", default_price))

    breakdown = monthly_cost_breakdown(project, daily_orders, price)
    net_profit = breakdown["net_profit"]
    revenue = breakdown["revenue"]
    variable_total = breakdown["variable_total"]

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = math.inf

    unit_variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    contribution_per_order = price * (1 - unit_variable_ratio)

    break_even = _break_even_daily_orders(project, price)
    if math.isinf(break_even) or daily_orders <= 0:
        margin_of_safety = 0.0
    else:
        margin_of_safety = (daily_orders - break_even) / daily_orders

    category_contribution = {
        name: contribution_per_order * float(ratio)
        for name, ratio in (project.categories or {}).items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "monthly_revenue": revenue,
        "gross_profit_margin": breakdown["gross_margin"],
        "gross_profit": breakdown["gross_profit"],
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": breakdown["fixed_total"],
        "net_profit": net_profit,
        "annual_net_profit": net_profit * MONTHS_PER_YEAR,
        "payback_period_months": payback,
        "contribution_per_order": contribution_per_order,
        "variable_cost_ratio": variable_total / revenue if revenue > 0 else 0.0,
        "break_even_daily_orders": break_even,
        "margin_of_safety_rate": margin_of_safety,
        "cost_breakdown": {
            "fixed": {
                "rent": breakdown["rent"],
                "labor": breakdown["labor"],
                "marketing": breakdown["marketing"],
                "depreciation": breakdown["depreciation"],
            },
            "variable": {
                "ingredient": breakdown["ingredient_cost"],
                "packaging": breakdown["packaging_cost"],
                "commission": breakdown["commission_cost"],
                "platform_fee": breakdown["platform_fee_cost"],
            },
        },
        "category_contribution": category_contribution,
    }


def _net_profit_for_project(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _sensitivity_impacts(project: Project, base_net_profit: float) -> List[Tuple[str, float]]:
    """Net profit change when each factor rises by SENSITIVITY_STEP, sorted by magnitude."""
    impacts: List[Tuple[str, float]] = []
    for label, field_name in SENSITIVITY_FIELDS:
        base_value = float(getattr(project, field_name))
        raised = replace(project, **{field_name: base_value * (1 + SENSITIVITY_STEP)})
        impact = _net_profit_for_project(raised) - base_net_profit
        impacts.append((label, round(impact, 2)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    return impacts


def _build_suggestions(project: Project, analysis: dict, impacts: List[Tuple[str, float]]) -> List[str]:
    items: List[Tuple[int, str]] = []
    net_profit = float(analysis["net_profit"])
    revenue = float(analysis["monthly_revenue"])
    gross_margin = float(analysis["gross_profit_margin"])
    payback = float(analysis["payback_period_months"])
    daily = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    if net_profit <= 0:
        items.append((0, "Net profit is not positive at the forecast volume: prioritise lifting daily "
                         "orders and cutting fixed costs before expansion."))
    if math.isinf(break_even):
        items.append((0, "The store never reaches break-even under current assumptions; "
                         "re-examine pricing, conversion and cost structure."))
    elif break_even > daily:
        items.append((1, f"Daily orders must rise from {daily:.1f} to {break_even:.1f} to break even."))
    if gross_margin < BENCHMARKS["gross_margin_min"]:
        items.append((1, f"Gross margin {gross_margin:.1%} is below the {BENCHMARKS['gross_margin_min']:.0%} "
                         "benchmark: review menu pricing and procurement."))
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_ratio_max"]:
        items.append((2, f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} exceeds the "
                         f"{BENCHMARKS['ingredient_ratio_max']:.0%} benchmark: negotiate bulk supply contracts "
                         "and reduce waste."))
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        fee_ratio = project.commission_rate + project.platform_fee_rate
        if rent_ratio > BENCHMARKS["rent_ratio_max"]:
            items.append((2, f"Rent takes {rent_ratio:.1%} of revenue (benchmark "
                             f"{BENCHMARKS['rent_ratio_max']:.0%}): consider lease renegotiation or a smaller site."))
        if labor_ratio > BENCHMARKS["labor_ratio_max"]:
            items.append((2, f"Labor takes {labor_ratio:.1%} of revenue (benchmark "
                             f"{BENCHMARKS['labor_ratio_max']:.0%}): optimise scheduling by peak periods."))
        if fee_ratio > BENCHMARKS["commission_and_fee_max"]:
            items.append((3, f"Commission and platform fees total {fee_ratio:.1%} of sales (benchmark "
                             f"{BENCHMARKS['commission_and_fee_max']:.0%}): push direct ordering channels."))
    if math.isinf(payback) or payback > BENCHMARKS["payback_months_max"]:
        shown = "never" if math.isinf(payback) else f"{payback:.1f} months"
        items.append((1, f"Payback period is {shown} (target {BENCHMARKS['payback_months_max']:.0f} months)."))
    if project.conversion_rate < BENCHMARKS["conversion_rate_min"]:
        items.append((2, f"In-store conversion {project.conversion_rate:.0%} is below the "
                         f"{BENCHMARKS['conversion_rate_min']:.0%} benchmark: improve storefront and menu display."))
    if impacts:
        label, value = impacts[0]
        items.append((4, f"Most sensitive factor: {label} (net profit changes by {value:+,.0f} "
                         f"per +{SENSITIVITY_STEP:.0%}); monitor it closely."))

    items.sort(key=lambda item: item[0])
    if not items:
        items.append((9, "Operating metrics are within benchmarks; maintain current operations and review monthly."))
    return [text for _, text in items[:MAX_SUGGESTIONS]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank key factors by their effect on net profit and generate optimisation suggestions.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list[(factor name, net profit change per +10%)]}
    """
    base_net = float(analysis_results["net_profit"])
    impacts = _sensitivity_impacts(project, base_net)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
