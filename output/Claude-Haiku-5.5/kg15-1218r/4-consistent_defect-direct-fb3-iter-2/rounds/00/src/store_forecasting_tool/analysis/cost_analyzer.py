"""Cost structure, profit, break-even, contribution, tier and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.validators import BENCHMARKS, RANGE_LIMITS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_DELTA = 0.10

# (minimum daily orders, discount on ingredient cost) for bulk purchasing.
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((0, 0.0), (300, 0.03), (500, 0.06))
# (minimum daily orders, reduction in delivery commission rate) for delivery subsidies.
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((0, 0.0), (250, 0.01), (400, 0.02))

CATEGORY_PRICE_INDEX: Dict[str, float] = {"main": 1.0, "side": 0.6, "beverage": 0.4}

SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)

GENERIC_SUGGESTIONS = (
    "Adjust the category mix toward the benchmark main/side/beverage split of 50/25/25 to lift in-store conversion.",
    "Schedule staffing against the weekday, weekend and holiday demand curves to control core labor cost.",
    "Review the platform subsidy rate, since demand response depends on price elasticity.",
    "Track monthly KPIs against the break-even order volume and review them every month.",
)


def _tier_value(tiers, orders: float) -> float:
    value = 0.0
    for threshold, tier_value in tiers:
        if orders >= threshold:
            value = tier_value
    return value


def _months_text(value: float) -> str:
    return "not reached" if math.isinf(value) else f"{value:.1f}"


def benchmark_metrics(project, results: Dict[str, Any]) -> Dict[str, float]:
    """Metrics used for benchmark comparison."""
    revenue = float(results["monthly_revenue"])
    return {
        "gross_profit_margin": float(results["gross_profit_margin"]),
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "conversion_rate": project.conversion_rate,
        "rent_to_revenue": project.monthly_rent / revenue if revenue > 0 else 1.0,
        "labor_to_revenue": project.monthly_labor_cost / revenue if revenue > 0 else 1.0,
        "payback_period_months": float(results["payback_period_months"]),
    }


def analyze_costs_and_profits(project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyse cost structure, profitability, payback and break-even for a project."""
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get(
        "subsidized_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))

    bulk_discount = _tier_value(INGREDIENT_BULK_TIERS, orders)
    delivery_reduction = _tier_value(DELIVERY_SUBSIDY_TIERS, orders)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - bulk_discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_rate = max(0.0, project.commission_rate - delivery_reduction)
    platform_rate = project.platform_fee_rate

    ingredient_cost = price * ingredient_ratio
    packaging_cost = price * packaging_ratio
    commission_cost = price * commission_rate
    platform_cost = price * platform_rate

    cogs_per_order = ingredient_cost + packaging_cost
    selling_per_order = commission_cost + platform_cost
    gross_per_order = price - cogs_per_order
    contribution_per_order = gross_per_order - selling_per_order
    gross_margin = gross_per_order / price if price > 0 else 0.0

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = orders * price * DAYS_PER_MONTH
    monthly_gross_profit = gross_per_order * monthly_orders
    monthly_contribution = contribution_per_order * monthly_orders

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_costs.values())
    net_profit = monthly_contribution - monthly_fixed

    cash_profit = net_profit + depreciation
    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_profit > 0:
        payback = project.initial_investment / cash_profit
    else:
        payback = math.inf

    if contribution_per_order > 0:
        break_even_monthly = monthly_fixed / contribution_per_order
        break_even_daily = break_even_monthly / DAYS_PER_MONTH
    else:
        break_even_monthly = math.inf
        break_even_daily = math.inf

    if math.isinf(break_even_daily):
        safety_margin = -1.0
    elif orders > 0:
        safety_margin = 1.0 - break_even_daily / orders
    else:
        safety_margin = -1.0

    # Break-even curve: monthly net profit across a range of average daily orders.
    upper = max(orders * 2.0, 50.0)
    if not math.isinf(break_even_daily):
        upper = max(upper, break_even_daily * 1.5)
    steps = 20
    daily_points = [upper * i / steps for i in range(steps + 1)]
    profit_points = [o * DAYS_PER_MONTH * contribution_per_order - monthly_fixed for o in daily_points]

    weight = sum(ratio * CATEGORY_PRICE_INDEX.get(cat, 1.0) for cat, ratio in project.categories.items())
    unit_contribution: Dict[str, float] = {}
    variable_ratio = ingredient_ratio + packaging_ratio + commission_rate + platform_rate
    for cat in project.categories:
        index = CATEGORY_PRICE_INDEX.get(cat, 1.0)
        category_price = price * index / weight if weight > 0 else price
        unit_contribution[cat] = category_price * (1.0 - variable_ratio)

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_contribution": monthly_contribution,
        "monthly_fixed_cost": monthly_fixed,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_orders": break_even_monthly,
        "safety_margin": safety_margin,
        "break_even_curve": {
            "daily_orders": [round(v, 2) for v in daily_points],
            "monthly_net_profit": [round(v, 2) for v in profit_points],
        },
        "category_unit_contribution": {k: round(v, 4) for k, v in unit_contribution.items()},
        "cost_structure": {
            "fixed_monthly": fixed_costs,
            "variable_per_order": {
                "ingredients": ingredient_cost,
                "packaging": packaging_cost,
                "commission": commission_cost,
                "platform_fee": platform_cost,
            },
            "tier_effects": {
                "ingredient_bulk_discount": bulk_discount,
                "delivery_commission_reduction": delivery_reduction,
            },
        },
    }


def _evaluate_variant(project, name: str, value: float) -> float:
    low, high = RANGE_LIMITS[name]
    value = min(max(value, low), high)
    variant = replace(project, **{name: value})
    prediction = predict_daily_orders(variant)
    return float(analyze_costs_and_profits(variant, prediction)["net_profit"])


def perform_sensitivity_analysis(project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by impact on monthly net profit (+/-10% change) and suggest improvements."""
    impacts: List[Tuple[str, float]] = []
    for name in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, name))
        up = _evaluate_variant(project, name, base_value * (1.0 + SENSITIVITY_DELTA))
        down = _evaluate_variant(project, name, base_value * (1.0 - SENSITIVITY_DELTA))
        impacts.append((name, abs(up - down) / 2.0))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {
        "sensitivity_analysis": impacts,
        "suggestions": suggestions,
        "baseline_net_profit": float(analysis_results.get("net_profit", 0.0)),
    }


def _build_suggestions(project, results: Dict[str, Any], impacts: List[Tuple[str, float]]) -> List[str]:
    metrics = benchmark_metrics(project, results)
    candidates: List[str] = []

    margin_low = BENCHMARKS["gross_profit_margin"][0]
    if metrics["gross_profit_margin"] < margin_low:
        candidates.append(
            f"Gross profit margin is {metrics['gross_profit_margin']:.1%}, below the {margin_low:.0%} benchmark: "
            f"review the ingredient cost ratio ({project.ingredient_cost_ratio:.1%}), tighten portion control "
            "and negotiate bulk supply contracts.")

    rent_high = BENCHMARKS["rent_to_revenue"][1]
    if metrics["rent_to_revenue"] > rent_high:
        candidates.append(
            f"Rent takes {metrics['rent_to_revenue']:.1%} of revenue (benchmark up to {rent_high:.0%}): "
            "renegotiate the lease or improve revenue per square meter.")

    labor_high = BENCHMARKS["labor_to_revenue"][1]
    if metrics["labor_to_revenue"] > labor_high:
        candidates.append(
            f"Core labor takes {metrics['labor_to_revenue']:.1%} of revenue (benchmark up to {labor_high:.0%}): "
            "optimise shift scheduling against the demand curves.")

    payback_limit = BENCHMARKS["payback_period_months"][1]
    if results["payback_period_months"] > payback_limit:
        candidates.append(
            f"Payback period of {_months_text(results['payback_period_months'])} months exceeds "
            f"{payback_limit:.0f} months: reduce the initial investment or raise contribution per order.")

    commission_high = BENCHMARKS["commission_rate"][1]
    if metrics["commission_rate"] > commission_high or metrics["platform_fee_rate"] > BENCHMARKS["platform_fee_rate"][1]:
        candidates.append(
            f"Delivery commission ({project.commission_rate:.1%}) and platform fee ({project.platform_fee_rate:.1%}) "
            "are high: negotiate platform terms and grow direct-ordering channels.")

    if results["safety_margin"] < 0.2:
        candidates.append(
            f"Safety margin over break-even is only {results['safety_margin']:.1%}: increase exposure through "
            "promotions and lift order conversion.")

    bulk_threshold = INGREDIENT_BULK_TIERS[1][0]
    if results["predicted_daily_orders"] < bulk_threshold:
        candidates.append(
            f"Lifting daily orders from {results['predicted_daily_orders']:.0f} to {bulk_threshold:.0f} unlocks the "
            "ingredient bulk-purchase discount and the first delivery subsidy tier.")

    if impacts:
        top_name, top_impact = impacts[0]
        candidates.append(
            f"Net profit is most sensitive to {top_name} (a 10% change moves monthly net profit by about "
            f"{top_impact:,.0f}): prioritise managing this factor.")

    suggestions = candidates[:5]
    for generic in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        suggestions.append(generic)
    return suggestions[:5]
