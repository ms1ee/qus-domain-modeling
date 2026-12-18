"""Cost structure, contribution margin, break-even, sensitivity and improvement analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import DEFAULT_INGREDIENT_TIERS

DAYS_PER_MONTH = 30.0
DEPRECIATION_MONTHS = 36
SENSITIVITY_SHIFT = 0.10
GROSS_MARGIN_BENCHMARK = 65.0
LABOR_RATIO_BENCHMARK = 0.22
RENT_RATIO_BENCHMARK = 0.10
MARKETING_RATIO_BENCHMARK = 0.05
PLATFORM_RATIO_BENCHMARK = 0.24
PAYBACK_BENCHMARK_MONTHS = 24.0

# (label, input key) pairs used for sensitivity ranking.
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Daily order volume", "daily_orders"),
    ("Customer unit price", "unit_price"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor"),
    ("Monthly marketing cost", "monthly_marketing"),
    ("Initial investment (depreciation)", "initial_investment"),
)

FALLBACK_SUGGESTIONS: Tuple[str, ...] = (
    "Introduce combo meals to raise the average ticket size.",
    "Use off-peak promotions to lift weekday traffic in slow hours.",
    "Review the category mix toward higher-margin items.",
    "Track daily KPIs weekly against industry benchmarks.",
)


def _tiers(project: Any) -> Sequence[Tuple[float, float]]:
    return getattr(project, "ingredient_cost_tiers", DEFAULT_INGREDIENT_TIERS)


def _tier_discount(daily_orders: float, tiers: Sequence[Tuple[float, float]]) -> float:
    discount = 0.0
    for threshold, rate in tiers:
        if daily_orders >= float(threshold):
            discount = max(discount, float(rate))
    return discount


def _compute_financials(inputs: Dict[str, float], tiers: Sequence[Tuple[float, float]]) -> Dict[str, Any]:
    """Core unit-economics and monthly P&L for given inputs."""
    daily_orders = float(inputs["daily_orders"])
    price = float(inputs["unit_price"])
    ingredient_ratio = float(inputs["ingredient_ratio"])
    packaging_ratio = float(inputs["packaging_ratio"])
    commission_rate = float(inputs["commission_rate"])
    platform_fee_rate = float(inputs["platform_fee_rate"])
    rent = float(inputs["monthly_rent"])
    labor = float(inputs["monthly_labor"])
    marketing = float(inputs["monthly_marketing"])
    investment = float(inputs["initial_investment"])

    discount = _tier_discount(daily_orders, tiers)
    effective_ingredient = ingredient_ratio * (1.0 - discount)
    variable_ratio = effective_ingredient + packaging_ratio + commission_rate + platform_fee_rate

    contribution_per_order = price * (1.0 - variable_ratio)
    variable_cost_per_order = price * variable_ratio
    contribution_margin_ratio = contribution_per_order / price if price > 0 else 0.0

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = price * monthly_orders
    monthly_variable_cost = variable_cost_per_order * monthly_orders
    depreciation = investment / DEPRECIATION_MONTHS
    monthly_fixed = rent + labor + marketing + depreciation
    monthly_net = contribution_per_order * monthly_orders - monthly_fixed

    gross_margin_pct = (1.0 - effective_ingredient - packaging_ratio) * 100.0 if price > 0 else 0.0

    if investment <= 0:
        payback = 0.0
    elif monthly_net > 0:
        payback = investment / monthly_net
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = float("inf")

    return {
        "ingredient_discount_rate": discount,
        "effective_ingredient_ratio": effective_ingredient,
        "variable_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable_cost,
        "depreciation": depreciation,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_net_profit": monthly_net,
        "gross_margin_pct": gross_margin_pct,
        "payback_months": payback,
        "break_even_daily_orders": break_even_daily,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
    }


def _base_inputs(project: Any, analysis_results: Dict[str, Any]) -> Dict[str, float]:
    return {
        "daily_orders": float(analysis_results["predicted_daily_orders"]),
        "unit_price": float(analysis_results["avg_item_price"]),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor": float(project.monthly_labor_cost),
        "monthly_marketing": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def analyze_costs_and_profits(project: Any, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute KPIs, cost structure and break-even figures.

    Monetary values are per month unless noted. ``net_profit`` is monthly net
    profit. ``payback_period_months`` is ``float('inf')`` when the store never
    pays back. No value is None.
    """
    subsidy = float(getattr(project, "platform_subsidy_rate", 0.0))
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    default_price = float(project.avg_item_price) * (1.0 - subsidy)
    unit_price = float(prediction_results.get("customer_unit_price", default_price))

    inputs = {
        "daily_orders": daily_orders,
        "unit_price": unit_price,
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor": float(project.monthly_labor_cost),
        "monthly_marketing": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }
    fin = _compute_financials(inputs, _tiers(project))

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": float(fin["gross_margin_pct"]),
        "net_profit": float(fin["monthly_net_profit"]),
        "payback_period_months": float(fin["payback_months"]),
        "monthly_orders": float(fin["monthly_orders"]),
        "monthly_revenue": float(fin["monthly_revenue"]),
        "monthly_variable_cost": float(fin["monthly_variable_cost"]),
        "monthly_fixed_cost": float(fin["monthly_fixed_cost"]),
        "fixed_cost_breakdown": {
            "rent": float(fin["rent"]),
            "labor": float(fin["labor"]),
            "marketing": float(fin["marketing"]),
            "depreciation": float(fin["depreciation"]),
        },
        "variable_cost_per_order": float(fin["variable_cost_per_order"]),
        "contribution_per_order": float(fin["contribution_per_order"]),
        "contribution_margin_ratio": float(fin["contribution_margin_ratio"]),
        "break_even_daily_orders": float(fin["break_even_daily_orders"]),
        "ingredient_discount_rate": float(fin["ingredient_discount_rate"]),
        "effective_ingredient_ratio": float(fin["effective_ingredient_ratio"]),
        "initial_investment": float(project.initial_investment),
        "platform_subsidy_rate": subsidy,
        "conversion_stages": list(prediction_results.get("conversion_stages", [])),
        "demand_curves": list(prediction_results.get("demand_curves", [])),
    }


def _build_suggestions(
    project: Any,
    base: Dict[str, float],
    fin: Dict[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[str] = []
    revenue = fin["monthly_revenue"]
    labor_ratio = base["monthly_labor"] / revenue if revenue > 0 else 0.0
    rent_ratio = base["monthly_rent"] / revenue if revenue > 0 else 0.0
    marketing_ratio = base["monthly_marketing"] / revenue if revenue > 0 else 0.0
    platform_ratio = base["commission_rate"] + base["platform_fee_rate"]

    gross = fin["gross_margin_pct"]
    if gross < GROSS_MARGIN_BENCHMARK:
        candidates.append(
            f"Lower food cost: gross margin is {gross:.1f}% versus the {GROSS_MARGIN_BENCHMARK:.0f}% "
            "benchmark. Tighten portion control, renegotiate supplier prices and use bulk purchasing tiers."
        )
    if labor_ratio > LABOR_RATIO_BENCHMARK:
        candidates.append(
            f"Align staffing with the demand curve: labor is {labor_ratio:.0%} of revenue versus a "
            f"{LABOR_RATIO_BENCHMARK:.0%} benchmark. Use peak-hour rostering and cross-trained staff."
        )
    if rent_ratio > RENT_RATIO_BENCHMARK:
        candidates.append(
            f"Reduce the rent burden: rent is {rent_ratio:.0%} of revenue versus a "
            f"{RENT_RATIO_BENCHMARK:.0%} benchmark. Renegotiate the lease or adjust the floor-space plan."
        )
    if platform_ratio > PLATFORM_RATIO_BENCHMARK:
        candidates.append(
            f"Reduce platform dependence: commissions and fees take {platform_ratio:.0%} of order value. "
            "Grow direct ordering and membership channels."
        )
    if marketing_ratio > MARKETING_RATIO_BENCHMARK:
        candidates.append(
            f"Refocus marketing spend: marketing is {marketing_ratio:.0%} of revenue versus a "
            f"{MARKETING_RATIO_BENCHMARK:.0%} benchmark. Keep only channels with measurable order conversion."
        )
    be = fin["break_even_daily_orders"]
    orders = base["daily_orders"]
    if math.isfinite(be) and orders < be:
        candidates.append(
            f"Order volume ({orders:.1f}/day) is below break-even ({be:.1f}/day). "
            "Prioritise traffic-building actions such as delivery-area expansion and loyalty offers."
        )
    payback = fin["payback_months"]
    if not math.isfinite(payback) or payback > PAYBACK_BENCHMARK_MONTHS:
        candidates.append(
            "Improve payback: the investment is not recovered within the "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f}-month target. Lower capital spending or raise contribution per order."
        )
    if ranking:
        top_label = ranking[0][0]
        candidates.append(
            f"Monitor '{top_label}' most closely: it has the largest impact on monthly net profit."
        )

    suggestions = candidates[:5]
    for fallback in FALLBACK_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if fallback not in suggestions:
            suggestions.append(fallback)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Any, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank profit drivers by impact and generate 3-5 improvement suggestions.

    ``sensitivity_analysis`` is a list of ``(factor name, impact)`` pairs sorted by
    impact, where impact is the swing in monthly net profit for a +/-10% change.
    """
    tiers = _tiers(project)
    base = _base_inputs(project, analysis_results)
    base_fin = _compute_financials(base, tiers)

    ranking: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        low_inputs = dict(base)
        high_inputs = dict(base)
        low_inputs[key] = base[key] * (1.0 - SENSITIVITY_SHIFT)
        high_inputs[key] = base[key] * (1.0 + SENSITIVITY_SHIFT)
        low_net = _compute_financials(low_inputs, tiers)["monthly_net_profit"]
        high_net = _compute_financials(high_inputs, tiers)["monthly_net_profit"]
        ranking.append((label, float(abs(high_net - low_net))))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, base, base_fin, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
