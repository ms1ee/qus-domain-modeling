"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any

from ..core.project_models import (
    BENCHMARKS,
    DAYS_PER_MONTH,
    LABOR_RATIO_BENCHMARK,
    RENT_RATIO_BENCHMARK,
    Project,
)

DEPRECIATION_MONTHS = 36
SENSITIVITY_SHIFT = 0.10
INF = float("inf")

# (display label, parameter key in the evaluation dict)
SENSITIVITY_FACTORS: list[tuple[str, str]] = [
    ("Average item price", "price"),
    ("Daily order volume", "orders"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "rent"),
    ("Monthly labor cost", "labor"),
    ("Monthly marketing cost", "marketing"),
    ("Initial investment", "initial"),
]


def ingredient_tier_discount(monthly_orders: float) -> float:
    """Bulk-purchasing discount applied to the ingredient cost ratio."""
    if monthly_orders >= 6000:
        return 0.10
    if monthly_orders >= 3000:
        return 0.05
    return 0.0


def platform_fee_reduction(monthly_orders: float) -> float:
    """Delivery subsidy: platform fee reduction once volume thresholds are met."""
    if monthly_orders >= 4500:
        return 0.02
    return 0.0


def _base_params(project: Project, orders: float) -> dict[str, float]:
    return {
        "price": float(project.avg_item_price),
        "orders": float(orders),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "initial": float(project.initial_investment),
    }


def _evaluate(p: dict[str, float]) -> dict[str, Any]:
    """Compute the full cost and profit structure for one parameter set."""
    price = max(0.0, p["price"])
    daily_orders = max(0.0, p["orders"])
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ing_discount = ingredient_tier_discount(monthly_orders)
    fee_cut = platform_fee_reduction(monthly_orders)
    ingredient_ratio = p["ingredient_ratio"] * (1.0 - ing_discount)
    platform_fee = max(0.0, p["platform_fee_rate"] - fee_cut)

    ingredient_per = price * ingredient_ratio
    packaging_per = price * p["packaging_ratio"]
    commission_per = price * p["commission_rate"]
    platform_per = price * platform_fee
    variable_per = ingredient_per + packaging_per + commission_per + platform_per
    contribution_per = price - variable_per
    contribution_ratio = contribution_per / price if price > 0 else 0.0

    depreciation = p["initial"] / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": p["rent"],
        "labor": p["labor"],
        "marketing": p["marketing"],
        "depreciation": depreciation,
    }
    fixed_monthly = sum(fixed_breakdown.values())

    monthly_revenue = monthly_orders * price
    monthly_variable = monthly_orders * variable_per
    net_monthly = monthly_orders * contribution_per - fixed_monthly

    gross_margin = (price - ingredient_per - packaging_per) / price if price > 0 else 0.0

    if contribution_per > 0:
        bep_daily = fixed_monthly / (DAYS_PER_MONTH * contribution_per)
    else:
        bep_daily = INF
    bep_revenue = fixed_monthly / contribution_ratio if contribution_ratio > 0 else INF

    if bep_daily != INF and daily_orders > 0:
        margin_of_safety = (daily_orders - bep_daily) / daily_orders
    elif bep_daily == INF:
        margin_of_safety = -1.0
    else:
        margin_of_safety = 0.0

    if net_monthly > 0:
        payback = p["initial"] / net_monthly if p["initial"] > 0 else 0.0
    else:
        payback = INF

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": fixed_monthly,
        "fixed_cost_breakdown": fixed_breakdown,
        "ingredient_cost_per_order": ingredient_per,
        "packaging_cost_per_order": packaging_per,
        "commission_per_order": commission_per,
        "platform_fee_per_order": platform_per,
        "variable_cost_per_order": variable_per,
        "contribution_margin_per_order": contribution_per,
        "contribution_margin_ratio": contribution_ratio,
        "gross_profit_margin": gross_margin,
        "net_profit": net_monthly,
        "daily_net_profit": net_monthly / DAYS_PER_MONTH,
        "payback_period_months": payback,
        "break_even_daily_orders": bep_daily,
        "break_even_monthly_revenue": bep_revenue,
        "margin_of_safety": margin_of_safety,
        "ingredient_tier_discount": ing_discount,
        "platform_fee_reduction": fee_cut,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Compute KPIs, cost structure and break-even data.

    Returns a dict whose values are never None. ``payback_period_months`` is
    ``float('inf')`` when the store does not pay back.
    """
    if "predicted_daily_orders" not in prediction_results:
        raise KeyError("prediction_results must contain 'predicted_daily_orders'.")
    orders = float(prediction_results["predicted_daily_orders"])
    metrics = _evaluate(_base_params(project, orders))
    customer_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))

    result: dict[str, Any] = {
        "predicted_daily_orders": orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": customer_price,
    }
    result.update(metrics)
    return result


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator <= 0:
        return None
    return numerator / denominator


def _build_suggestions(project: Project, res: dict[str, Any],
                       ranking: list[tuple[str, float]]) -> list[str]:
    candidates: list[tuple[int, str]] = []
    revenue = float(res.get("monthly_revenue", 0.0))

    ing_hi = BENCHMARKS["ingredient_cost_ratio"][1]
    if project.ingredient_cost_ratio > ing_hi:
        candidates.append((1, (
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} exceeds the "
            f"{ing_hi:.0%} benchmark: negotiate bulk purchasing contracts and tighten "
            "portioning standards.")))

    labor_ratio = _ratio(project.monthly_labor_cost, revenue)
    if labor_ratio is not None and labor_ratio > LABOR_RATIO_BENCHMARK[1]:
        candidates.append((2, (
            f"Labor cost is {labor_ratio:.0%} of revenue (benchmark up to "
            f"{LABOR_RATIO_BENCHMARK[1]:.0%}): adopt peak-hour shift scheduling and "
            "cross-train core staff.")))

    rent_ratio = _ratio(project.monthly_rent, revenue)
    if rent_ratio is not None and rent_ratio > RENT_RATIO_BENCHMARK[1]:
        candidates.append((2, (
            f"Rent is {rent_ratio:.0%} of revenue (benchmark up to "
            f"{RENT_RATIO_BENCHMARK[1]:.0%}): renegotiate the lease or seek a site "
            "with higher traffic per rent unit.")))

    channel_cost = project.commission_rate + project.platform_fee_rate
    if channel_cost > 0.25:
        candidates.append((3, (
            f"Commission and platform fees total {channel_cost:.0%} of price: grow "
            "private-domain and membership channels to reduce delivery dependence.")))

    conv_lo = BENCHMARKS["conversion_rate"][0]
    if project.conversion_rate < conv_lo:
        candidates.append((1, (
            f"In-store conversion of {project.conversion_rate:.0%} is below the "
            f"{conv_lo:.0%} benchmark: improve signature dishes, menu layout and "
            "service speed.")))

    price_lo = BENCHMARKS["avg_item_price"][0]
    if project.avg_item_price < price_lo:
        candidates.append((3, (
            "Average item price is below the benchmark: introduce combo sets and "
            "add-on upsells to lift the average ticket.")))

    payback = res.get("payback_period_months", INF)
    if payback == INF or payback > 24:
        candidates.append((1, (
            "Payback period exceeds 24 months or is not reached: reduce initial "
            "investment or improve monthly net profit before committing capital.")))

    safety = res.get("margin_of_safety", 0.0)
    if safety < 0.2:
        candidates.append((2, (
            f"Break-even safety margin is {safety:.0%}: build traffic and repeat "
            "orders to widen the buffer above break-even volume.")))

    if ranking:
        candidates.append((2, (
            f"Give priority attention to '{ranking[0][0]}', the most sensitive profit "
            "driver in the sensitivity ranking.")))

    fillers = [
        "Track actual versus forecast order volume weekly and recalibrate the subsidy rate.",
        "Align weekend and holiday staffing with the forecast fluctuation curve.",
        "Review the menu category mix quarterly to protect in-store conversion.",
        "Monitor the payback period and net profit every quarter after opening.",
    ]

    candidates.sort(key=lambda item: item[0])
    suggestions: list[str] = []
    for _, text in candidates:
        if text not in suggestions:
            suggestions.append(text)
    for text in fillers:
        if len(suggestions) >= 3:
            break
        if text not in suggestions:
            suggestions.append(text)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank profit drivers by impact and generate 3-5 optimisation suggestions.

    ``sensitivity_analysis`` is a list of ``(factor name, impact)`` pairs sorted by
    impact, where impact is the absolute change in monthly net profit when the
    factor moves by +/-10%.
    """
    if "predicted_daily_orders" not in analysis_results:
        raise KeyError("analysis_results must contain 'predicted_daily_orders'.")
    orders = float(analysis_results["predicted_daily_orders"])
    base = _base_params(project, orders)

    ranking: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up = dict(base)
        down = dict(base)
        up[key] = base[key] * (1.0 + SENSITIVITY_SHIFT)
        down[key] = base[key] * (1.0 - SENSITIVITY_SHIFT)
        swing = abs(_evaluate(up)["net_profit"] - _evaluate(down)["net_profit"])
        ranking.append((label, float(round(swing, 2))))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "sensitivity_analysis": ranking,
        "suggestions": suggestions,
    }
