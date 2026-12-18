"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.constants import (
    BENCHMARKS,
    BULK_INGREDIENT_DISCOUNT,
    BULK_PURCHASE_THRESHOLD,
    DELIVERY_SUBSIDY_DISCOUNT,
    DELIVERY_SUBSIDY_THRESHOLD,
    DEPRECIATION_MONTHS,
    MAX_PAYBACK_MONTHS,
    OPERATING_DAYS_PER_MONTH,
    SENSITIVITY_STEP,
)

SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("Average item price", "price"),
    ("Daily order volume", "orders"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
]


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if math.isfinite(result) else default


def _params_from_project(project) -> Dict[str, float]:
    keys = (
        "ingredient_cost_ratio",
        "packaging_cost_ratio",
        "commission_rate",
        "platform_fee_rate",
        "monthly_rent",
        "monthly_labor_cost",
        "monthly_marketing_cost",
        "initial_investment",
    )
    return {key: float(getattr(project, key)) for key in keys}


def _effective_ratios(params: Dict[str, float], orders: float) -> Tuple[float, float, List[str]]:
    """Apply tiered cost structures (bulk ingredient discount, delivery subsidy)."""
    ingredient = params["ingredient_cost_ratio"]
    platform = params["platform_fee_rate"]
    tiers: List[str] = []
    if orders >= BULK_PURCHASE_THRESHOLD:
        ingredient *= (1.0 - BULK_INGREDIENT_DISCOUNT)
        tiers.append(f"Bulk purchasing: ingredient ratio -{BULK_INGREDIENT_DISCOUNT:.0%} "
                     f"(>= {BULK_PURCHASE_THRESHOLD} orders/day)")
    if orders >= DELIVERY_SUBSIDY_THRESHOLD:
        platform *= (1.0 - DELIVERY_SUBSIDY_DISCOUNT)
        tiers.append(f"Delivery subsidy: platform fee -{DELIVERY_SUBSIDY_DISCOUNT:.0%} "
                     f"(>= {DELIVERY_SUBSIDY_THRESHOLD} orders/day)")
    return ingredient, platform, tiers


def _financials(price: float, orders: float, params: Dict[str, float]) -> Dict[str, Any]:
    ingredient, platform, tiers = _effective_ratios(params, orders)
    packaging = params["packaging_cost_ratio"]
    commission = params["commission_rate"]

    unit_variable = price * (ingredient + packaging + commission + platform)
    daily_revenue = price * orders
    monthly_revenue = daily_revenue * OPERATING_DAYS_PER_MONTH
    monthly_variable = unit_variable * orders * OPERATING_DAYS_PER_MONTH
    depreciation = params["initial_investment"] / DEPRECIATION_MONTHS
    fixed_costs = (params["monthly_rent"] + params["monthly_labor_cost"]
                   + params["monthly_marketing_cost"] + depreciation)
    net_profit = monthly_revenue - monthly_variable - fixed_costs
    gross_margin = 1.0 - ingredient - packaging if price > 0 else 0.0
    monthly_gross_profit = monthly_revenue * gross_margin

    return {
        "unit_variable_cost": unit_variable,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": fixed_costs,
        "depreciation": depreciation,
        "gross_profit_margin": gross_margin,
        "monthly_gross_profit": monthly_gross_profit,
        "net_profit": net_profit,
        "tiers": tiers,
        "effective_ingredient_ratio": ingredient,
        "effective_platform_fee_rate": platform,
    }


def _break_even_orders(fixed_costs: float, contribution_per_order: float) -> float:
    if contribution_per_order <= 0:
        return float("inf")
    return fixed_costs / (contribution_per_order * OPERATING_DAYS_PER_MONTH)


def _payback_months(initial_investment: float, monthly_net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return float("inf")
    return initial_investment / monthly_net_profit


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Compute cost structure, profitability and payback indicators.

    All returned values are concrete numbers; ``payback_period_months`` is
    ``float("inf")`` when the store never pays back and ``break_even_daily_orders``
    is ``float("inf")`` when the contribution margin is not positive.
    """
    orders = max(0.0, _as_float(prediction_results.get("predicted_daily_orders", 0.0)))
    price = _as_float(prediction_results.get("subsidized_unit_price", project.avg_item_price),
                      float(project.avg_item_price))
    params = _params_from_project(project)
    fin = _financials(price, orders, params)

    # Base (non-tiered) unit economics for break-even analysis
    base_variable_ratio = (params["ingredient_cost_ratio"] + params["packaging_cost_ratio"]
                           + params["commission_rate"] + params["platform_fee_rate"])
    contribution_per_order = price * (1.0 - base_variable_ratio)
    break_even = _break_even_orders(fin["monthly_fixed_costs"], contribution_per_order)
    payback = _payback_months(params["initial_investment"], fin["net_profit"])

    categories = {str(k): float(v) for k, v in dict(project.categories).items()}
    total_share = sum(categories.values())
    category_contribution = {}
    monthly_contribution = contribution_per_order * orders * OPERATING_DAYS_PER_MONTH
    for name, share in categories.items():
        normalized = share / total_share if total_share > 0 else 0.0
        category_contribution[name] = monthly_contribution * normalized

    return {
        "predicted_daily_orders": float(orders),
        "avg_item_price": float(price),
        "gross_profit_margin": float(fin["gross_profit_margin"]),
        "net_profit": float(fin["net_profit"]),
        "payback_period_months": float(payback),
        "daily_revenue": float(fin["daily_revenue"]),
        "monthly_revenue": float(fin["monthly_revenue"]),
        "monthly_gross_profit": float(fin["monthly_gross_profit"]),
        "monthly_variable_costs": float(fin["monthly_variable_costs"]),
        "monthly_fixed_costs": float(fin["monthly_fixed_costs"]),
        "unit_variable_cost": float(fin["unit_variable_cost"]),
        "contribution_margin_per_order": float(contribution_per_order),
        "contribution_margin_ratio": float(contribution_per_order / price) if price > 0 else 0.0,
        "break_even_daily_orders": float(break_even),
        "fixed_cost_breakdown": {
            "monthly_rent": params["monthly_rent"],
            "monthly_labor_cost": params["monthly_labor_cost"],
            "monthly_marketing_cost": params["monthly_marketing_cost"],
            "equipment_depreciation": fin["depreciation"],
        },
        "unit_cost_breakdown": {
            "ingredients": price * fin["effective_ingredient_ratio"],
            "packaging": price * params["packaging_cost_ratio"],
            "commission": price * params["commission_rate"],
            "platform_fee": price * fin["effective_platform_fee_rate"],
        },
        "category_contribution_monthly": category_contribution,
        "category_match_score": float(prediction_results.get("category_match_score", 0.5)),
        "applied_tiers": list(fin["tiers"]),
    }


def _build_suggestions(project, analysis_results: dict, params: Dict[str, float]) -> List[str]:
    candidates: List[str] = []
    revenue = _as_float(analysis_results.get("monthly_revenue", 0.0))
    orders = _as_float(analysis_results.get("predicted_daily_orders", 0.0))
    break_even = _as_float(analysis_results.get("break_even_daily_orders", float("inf")),
                           float("inf"))
    payback = _as_float(analysis_results.get("payback_period_months", float("inf")),
                        float("inf"))
    match = _as_float(analysis_results.get("category_match_score", 0.5), 0.5)

    ingredient = params["ingredient_cost_ratio"]
    if ingredient > BENCHMARKS["ingredient_cost_ratio"][1]:
        candidates.append(
            f"Ingredient cost ratio is {ingredient:.1%}, above the "
            f"{BENCHMARKS['ingredient_cost_ratio'][1]:.0%} benchmark: negotiate bulk "
            "purchasing contracts and tighten portion control."
        )

    if revenue > 0:
        rent_ratio = params["monthly_rent"] / revenue
        if rent_ratio > BENCHMARKS["rent_cost_ratio"][1]:
            candidates.append(
                f"Rent consumes {rent_ratio:.1%} of revenue: renegotiate the lease or "
                "evaluate a smaller or better-positioned site."
            )
        labor_ratio = params["monthly_labor_cost"] / revenue
        if labor_ratio > BENCHMARKS["labor_cost_ratio"][1]:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue: align shift scheduling with the "
                "weekday/weekend/holiday demand curve."
            )
        marketing_ratio = params["monthly_marketing_cost"] / revenue
        if marketing_ratio > BENCHMARKS["marketing_cost_ratio"][1]:
            candidates.append(
                f"Marketing spend is {marketing_ratio:.1%} of revenue: shift spend toward "
                "channels with measurable order return."
            )

    channel_ratio = params["commission_rate"] + params["platform_fee_rate"]
    if channel_ratio > BENCHMARKS["channel_cost_ratio"][1]:
        candidates.append(
            f"Platform commission and fees total {channel_ratio:.1%} of price: grow direct "
            "ordering through memberships and private-domain traffic."
        )

    if match < 0.7:
        candidates.append(
            "Category mix deviates from the benchmark (main 45% / side 25% / drink 20% / "
            "dessert 10%): rebalance the menu to lift in-store conversion."
        )

    if math.isfinite(break_even) and orders < break_even:
        candidates.append(
            f"Predicted orders ({orders:.0f}/day) are below break-even ({break_even:.0f}/day): "
            "focus on traffic generation and conversion improvement."
        )

    if not math.isfinite(payback) or payback > MAX_PAYBACK_MONTHS:
        candidates.append(
            f"Payback period exceeds {MAX_PAYBACK_MONTHS} months: review initial investment "
            "and fixed-cost levels."
        )

    fillers = [
        "Introduce bundle meals and beverage upsell to raise average order value.",
        "Track weekly order fluctuation and schedule promotions to fill demand troughs.",
        "Review price elasticity before running platform subsidies to protect margin.",
        "Monitor the tiered cost thresholds so bulk purchasing and delivery subsidies are reached.",
    ]
    for filler in fillers:
        if len(candidates) >= 3:
            break
        candidates.append(filler)

    return candidates[:5]


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit and build improvement suggestions.

    ``sensitivity_analysis`` is a list of ``(factor name, impact)`` pairs where
    impact is the change in monthly net profit when the factor rises by 10%,
    sorted by absolute impact (largest first).
    """
    orders = _as_float(analysis_results.get("predicted_daily_orders", 0.0))
    price = _as_float(analysis_results.get("avg_item_price", project.avg_item_price),
                      float(project.avg_item_price))
    params = _params_from_project(project)
    base_net = _financials(price, orders, params)["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        new_price, new_orders, new_params = price, orders, dict(params)
        if key == "price":
            new_price = price * (1.0 + SENSITIVITY_STEP)
        elif key == "orders":
            new_orders = orders * (1.0 + SENSITIVITY_STEP)
        else:
            new_params[key] = params[key] * (1.0 + SENSITIVITY_STEP)
        new_net = _financials(new_price, new_orders, new_params)["net_profit"]
        impacts.append((label, round(float(new_net - base_net), 2)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, params)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
