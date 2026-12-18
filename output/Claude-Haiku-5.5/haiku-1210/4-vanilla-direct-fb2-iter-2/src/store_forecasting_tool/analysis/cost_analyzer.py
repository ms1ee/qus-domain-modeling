"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import dataclasses
import math
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import Project

OPERATING_DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.4
EQUIPMENT_LIFE_MONTHS = 60

# Tiered cost structures: (minimum daily orders, discount), sorted high to low
BULK_INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((500, 0.08), (300, 0.05), (150, 0.02))
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((400, 0.20), (250, 0.10))

BENCHMARK_INGREDIENT_RATIO = 0.35
BENCHMARK_RENT_RATIO = 0.12
BENCHMARK_LABOR_RATIO = 0.25
BENCHMARK_MARKETING_RATIO = 0.08
BENCHMARK_CHANNEL_FEE_RATIO = 0.25
BENCHMARK_PAYBACK_MONTHS = 24.0

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("daily order volume", "orders"),
    ("customer unit price", "avg_item_price"),
    ("ingredient cost ratio", "ingredient_cost_ratio"),
    ("packaging cost ratio", "packaging_cost_ratio"),
    ("commission rate", "commission_rate"),
    ("platform fee rate", "platform_fee_rate"),
    ("monthly rent", "monthly_rent"),
    ("monthly labor cost", "monthly_labor_cost"),
    ("monthly marketing cost", "monthly_marketing_cost"),
    ("initial investment", "initial_investment"),
)

GENERIC_SUGGESTIONS: Tuple[str, ...] = (
    "Introduce peak-hour combo offers for weekday lunch and weekend traffic to lift order frequency.",
    "Consolidate supplier orders to reach the bulk-purchasing thresholds (150 / 300 / 500 daily orders).",
    "Track platform subsidy ROI every month and cap subsidy rates to protect the customer unit price.",
    "Review the category mix and shift weight toward high-conversion categories such as set meals.",
)


def _tier_discount(orders: float, tiers: Sequence[Tuple[float, float]]) -> float:
    for threshold, discount in tiers:
        if orders >= threshold:
            return discount
    return 0.0


def _run_cost_model(project: Project, orders: float, unit_price: float) -> Dict:
    """Compute the full monthly economics for a given daily order volume and unit price."""
    orders = max(float(orders), 0.0)
    unit_price = float(unit_price)

    ingredient_discount = _tier_discount(orders, BULK_INGREDIENT_TIERS)
    delivery_discount = _tier_discount(orders, DELIVERY_SUBSIDY_TIERS)
    effective_ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    effective_platform_rate = project.platform_fee_rate * (1.0 - delivery_discount)

    ingredient_per_order = unit_price * effective_ingredient_ratio
    packaging_per_order = unit_price * project.packaging_cost_ratio
    commission_per_order = unit_price * project.commission_rate
    platform_per_order = unit_price * effective_platform_rate
    variable_per_order = ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    contribution_per_order = unit_price - variable_per_order

    monthly_orders = orders * OPERATING_DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price
    monthly_variable_cost = monthly_orders * variable_per_order
    monthly_gross_profit = monthly_revenue - monthly_orders * (ingredient_per_order + packaging_per_order)

    depreciation = (
        project.initial_investment * EQUIPMENT_SHARE_OF_INVESTMENT / EQUIPMENT_LIFE_MONTHS
    )
    fixed_breakdown = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    monthly_fixed_cost = sum(fixed_breakdown.values())

    gross_margin = (monthly_gross_profit / monthly_revenue * 100.0) if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - monthly_variable_cost - monthly_fixed_cost

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    if contribution_per_order > 0:
        break_even_orders = monthly_fixed_cost / (contribution_per_order * OPERATING_DAYS_PER_MONTH)
    else:
        break_even_orders = math.inf

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_fixed_cost": monthly_fixed_cost,
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_per_order": variable_per_order,
        "variable_cost_breakdown_per_order": {
            "ingredient": ingredient_per_order,
            "packaging": packaging_per_order,
            "commission": commission_per_order,
            "platform_fee": platform_per_order,
        },
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": (contribution_per_order / unit_price * 100.0) if unit_price > 0 else 0.0,
        "break_even_daily_orders": break_even_orders,
        "effective_ingredient_cost_ratio": effective_ingredient_ratio,
        "effective_platform_fee_rate": effective_platform_rate,
        "ingredient_discount": ingredient_discount,
        "delivery_subsidy_discount": delivery_discount,
        "initial_investment": project.initial_investment,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict) -> Dict:
    """Analyse cost structure and profitability using the forecast results.

    Returns the required keys ``predicted_daily_orders``, ``avg_item_price``,
    ``gross_profit_margin`` (percent), ``net_profit`` (monthly), and
    ``payback_period_months`` (``math.inf`` when the store never pays back),
    together with supporting cost-structure details.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    default_price = project.avg_item_price * (1.0 - project.subsidy_rate)
    unit_price = float(prediction_results.get("effective_unit_price", default_price))
    return _run_cost_model(project, orders, unit_price)


def _net_profit_with_shift(
    project: Project, orders: float, unit_price: float, field_name: str, factor: float
) -> float:
    if field_name == "orders":
        orders = orders * factor
    elif field_name == "avg_item_price":
        unit_price = unit_price * factor
    else:
        project = dataclasses.replace(project, **{field_name: getattr(project, field_name) * factor})
    return _run_cost_model(project, orders, unit_price)["net_profit"]


def _share(value: float, revenue: float) -> float:
    return value / revenue if revenue > 0 else 0.0


def _build_suggestions(results: Dict, ranking: List[Tuple[str, float]]) -> List[str]:
    candidates: List[str] = []
    orders = float(results.get("predicted_daily_orders", 0.0))
    revenue = float(results.get("monthly_revenue", 0.0))
    fixed = results.get("fixed_cost_breakdown", {}) or {}
    ingredient_ratio = float(results.get("effective_ingredient_cost_ratio", 0.0))
    platform_rate = float(results.get("effective_platform_fee_rate", 0.0))
    commission_ratio = float(results.get("commission_rate_applied", 0.0))
    break_even = float(results.get("break_even_daily_orders", math.inf))
    payback = float(results.get("payback_period_months", math.inf))
    margin = float(results.get("gross_profit_margin", 0.0))

    if ingredient_ratio > BENCHMARK_INGREDIENT_RATIO:
        candidates.append(
            f"Ingredient cost ratio is {ingredient_ratio:.1%}, above the {BENCHMARK_INGREDIENT_RATIO:.0%} benchmark: "
            "renegotiate supplier contracts, standardise portions and reduce waste."
        )
    if margin < 60:
        candidates.append(
            f"Gross profit margin is {margin:.1f}%: review menu pricing and high-cost dishes to widen unit margins."
        )
    rent_share = _share(float(fixed.get("rent", 0.0)), revenue)
    if rent_share > BENCHMARK_RENT_RATIO:
        candidates.append(
            f"Rent takes {rent_share:.1%} of revenue (benchmark {BENCHMARK_RENT_RATIO:.0%}): "
            "negotiate rent steps or relocate to a lower-cost frontage."
        )
    labor_share = _share(float(fixed.get("core_labor", 0.0)), revenue)
    if labor_share > BENCHMARK_LABOR_RATIO:
        candidates.append(
            f"Core labor cost is {labor_share:.1%} of revenue (benchmark {BENCHMARK_LABOR_RATIO:.0%}): "
            "optimise shift scheduling and cross-train staff for peak periods."
        )
    marketing_share = _share(float(fixed.get("marketing", 0.0)), revenue)
    if marketing_share > BENCHMARK_MARKETING_RATIO:
        candidates.append(
            f"Marketing spend is {marketing_share:.1%} of revenue: shift budget toward measurable, high-ROI promotions."
        )
    channel_share = commission_ratio + platform_rate
    if channel_share > BENCHMARK_CHANNEL_FEE_RATIO:
        candidates.append(
            f"Channel commission and platform fees total {channel_share:.1%}: grow private-domain and membership orders."
        )
    if math.isinf(break_even) or break_even > orders:
        candidates.append(
            "Forecast orders are below the break-even volume: prioritise traffic and conversion growth before expansion."
        )
    elif break_even > 0.8 * orders:
        candidates.append(
            f"Safety margin is thin (break-even {break_even:.0f} vs forecast {orders:.0f} orders/day): "
            "protect order volume during slow periods."
        )
    if math.isinf(payback) or payback > BENCHMARK_PAYBACK_MONTHS:
        candidates.append(
            "Payback exceeds 24 months: reduce fixed costs or raise average order value to shorten the investment recovery."
        )
    if ranking:
        top_name, top_swing = ranking[0]
        candidates.append(
            f"Net profit is most sensitive to {top_name} (swing {top_swing:,.0f} per month): "
            "place the tightest controls on this driver."
        )

    suggestions = candidates[:5]
    for generic in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if generic not in suggestions:
            suggestions.append(generic)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict) -> Dict:
    """Rank profit drivers by their effect on monthly net profit.

    Each factor is moved by -10% and +10%; the swing (absolute difference in
    monthly net profit) measures its degree of impact.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, swing), ...]}``
    with the ranking sorted from most to least impactful.
    """
    orders = float(analysis_results["predicted_daily_orders"])
    unit_price = float(analysis_results["avg_item_price"])

    ranking: List[Tuple[str, float]] = []
    for label, field_name in SENSITIVITY_FACTORS:
        high = _net_profit_with_shift(project, orders, unit_price, field_name, 1.10)
        low = _net_profit_with_shift(project, orders, unit_price, field_name, 0.90)
        ranking.append((label, abs(high - low)))
    ranking.sort(key=lambda pair: pair[1], reverse=True)

    suggestions = _build_suggestions(analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
