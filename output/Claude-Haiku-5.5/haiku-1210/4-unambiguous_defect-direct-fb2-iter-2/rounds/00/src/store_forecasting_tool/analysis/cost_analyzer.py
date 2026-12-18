"""Cost structure, contribution margin, break-even, profitability and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36  # equipment and decoration depreciated over three years
SENSITIVITY_SHOCK = 0.10
MAX_SUGGESTIONS = 5

BENCHMARK_GROSS_MARGIN = 0.55
BENCHMARK_LABOR_RATIO = 0.28
BENCHMARK_RENT_RATIO = 0.12
BENCHMARK_MARKETING_RATIO = 0.08
BENCHMARK_PLATFORM_RATE = 0.18
BENCHMARK_PAYBACK_MONTHS = 24.0
BENCHMARK_CONVERSION = 0.25
BENCHMARK_SUBSIDY = 0.08
BENCHMARK_MARGIN_OF_SAFETY = 0.20

# Tiered cost structures: (monthly order threshold, multiplier/rate, description)
INGREDIENT_BULK_TIERS = (
    (9000.0, 0.90, "Ingredient bulk-purchase tier 2: food cost reduced by 10% (>= 9000 orders/month)"),
    (6000.0, 0.95, "Ingredient bulk-purchase tier 1: food cost reduced by 5% (>= 6000 orders/month)"),
)
DELIVERY_REBATE_TIERS = (
    (5000.0, 0.02, "Delivery threshold tier 2: 2% of price rebated (>= 5000 orders/month)"),
    (3000.0, 0.01, "Delivery threshold tier 1: 1% of price rebated (>= 3000 orders/month)"),
)

CATEGORY_MARGIN_FACTORS = {
    "drink": 1.30,
    "beverage": 1.30,
    "dessert": 1.15,
    "snack": 1.05,
    "staple": 0.90,
    "rice": 0.90,
    "noodle": 0.90,
    "meat": 0.85,
}

SENSITIVITY_FACTORS = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)

REQUIRED_RESULT_KEYS = (
    "net_profit",
    "monthly_revenue",
    "gross_profit_margin",
    "margin_of_safety",
    "payback_period_months",
    "monthly_orders",
    "avg_item_price",
    "monthly_fixed_cost",
)


def _tier(volume: float, tiers, default: float) -> tuple[float, str | None]:
    for threshold, rate, label in tiers:
        if volume >= threshold:
            return rate, label
    return default, None


def _category_factor(name: str) -> float:
    lowered = str(name).lower()
    for keyword, factor in CATEGORY_MARGIN_FACTORS.items():
        if keyword in lowered:
            return factor
    return 1.0


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict[str, Any]:
    """Analyze the monthly cost structure, margins, break-even and payback.

    Args:
        project: the store project.
        prediction_results: the dict returned by predict_daily_orders.

    Returns:
        dict with (among others) the keys "predicted_daily_orders", "avg_item_price",
        "gross_profit_margin", "net_profit" and "payback_period_months". No value is None;
        a store that never pays back gets payback_period_months = inf.
    """
    daily_orders = float(prediction_results["average_daily_orders"])
    price = float(
        prediction_results.get(
            "effective_unit_price",
            project.avg_item_price * (1.0 - project.subsidy_rate),
        )
    )
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ingredient_mult, ingredient_label = _tier(monthly_orders, INGREDIENT_BULK_TIERS, 1.0)
    rebate_rate, rebate_label = _tier(monthly_orders, DELIVERY_REBATE_TIERS, 0.0)

    cost_per_order = {
        "ingredient": price * project.ingredient_cost_ratio * ingredient_mult,
        "packaging": price * project.packaging_cost_ratio,
        "commission": price * project.commission_rate,
        "platform_fee": price * project.platform_fee_rate,
        "delivery_rebate": -price * rebate_rate,
    }
    variable_per_order = sum(cost_per_order.values())
    contribution_per_order = price - variable_per_order
    cogs_per_order = cost_per_order["ingredient"] + cost_per_order["packaging"]

    fixed_costs = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    monthly_fixed = sum(fixed_costs.values())

    monthly_revenue = monthly_orders * price
    monthly_variable = monthly_orders * variable_per_order
    gross_profit = monthly_orders * (price - cogs_per_order)
    gross_margin = _safe_div(gross_profit, monthly_revenue)
    net_profit = monthly_orders * contribution_per_order - monthly_fixed
    net_margin = _safe_div(net_profit, monthly_revenue)

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even_orders = monthly_fixed / contribution_per_order
    else:
        break_even_orders = float("inf")
    break_even_daily = break_even_orders / DAYS_PER_MONTH
    if math.isfinite(break_even_orders):
        margin_of_safety = _safe_div(monthly_orders - break_even_orders, monthly_orders)
    else:
        margin_of_safety = 0.0

    category_contribution = {
        str(name): round(contribution_per_order * _category_factor(name), 2)
        for name in project.categories
    }

    tier_adjustments = [label for label in (ingredient_label, rebate_label) if label]

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "variable_cost_per_order": variable_per_order,
        "contribution_margin_per_order": contribution_per_order,
        "contribution_margin_ratio": _safe_div(contribution_per_order, price),
        "break_even_monthly_orders": break_even_orders,
        "break_even_daily_orders": break_even_daily,
        "margin_of_safety": margin_of_safety,
        "cost_per_order": cost_per_order,
        "fixed_costs": fixed_costs,
        "tier_adjustments": tier_adjustments,
        "category_unit_contribution": category_contribution,
        "period_daily_orders": prediction_results.get("period_daily_orders", {}),
        "weekly_curve": prediction_results.get("weekly_curve", []),
        "subsidy_rate": project.subsidy_rate,
        "unit_price_before_subsidy": project.avg_item_price,
    }


def _net_profit_of(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _is_complete(results: dict) -> bool:
    return all(key in results for key in REQUIRED_RESULT_KEYS)


def _build_suggestions(project: Project, results: dict) -> list[str]:
    issues: list[tuple[float, str]] = []
    revenue = float(results["monthly_revenue"])
    gross_margin = float(results["gross_profit_margin"])
    net = float(results["net_profit"])

    if gross_margin < BENCHMARK_GROSS_MARGIN:
        gap = (BENCHMARK_GROSS_MARGIN - gross_margin) / BENCHMARK_GROSS_MARGIN
        issues.append((
            gap,
            f"Gross margin is {gross_margin:.1%}, below the {BENCHMARK_GROSS_MARGIN:.0%} benchmark: "
            "renegotiate ingredient and packaging supply contracts or review menu pricing and portion costs.",
        ))

    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARK_LABOR_RATIO:
            gap = (labor_ratio - BENCHMARK_LABOR_RATIO) / BENCHMARK_LABOR_RATIO
            issues.append((
                gap,
                f"Labor cost takes {labor_ratio:.1%} of revenue (benchmark <= {BENCHMARK_LABOR_RATIO:.0%}): "
                "optimize shift scheduling and align staffing with peak hours.",
            ))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARK_RENT_RATIO:
            gap = (rent_ratio - BENCHMARK_RENT_RATIO) / BENCHMARK_RENT_RATIO
            issues.append((
                gap,
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark <= {BENCHMARK_RENT_RATIO:.0%}): "
                "review the lease terms or target a location with higher traffic per rent unit.",
            ))
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > BENCHMARK_MARKETING_RATIO:
            gap = (marketing_ratio - BENCHMARK_MARKETING_RATIO) / BENCHMARK_MARKETING_RATIO
            issues.append((
                gap,
                f"Marketing spend is {marketing_ratio:.1%} of revenue (benchmark <= "
                f"{BENCHMARK_MARKETING_RATIO:.0%}): focus promotions on measurable conversion channels.",
            ))

    platform_rate = project.commission_rate + project.platform_fee_rate
    if platform_rate > BENCHMARK_PLATFORM_RATE:
        gap = (platform_rate - BENCHMARK_PLATFORM_RATE) / BENCHMARK_PLATFORM_RATE
        issues.append((
            gap,
            f"Platform commission and service fees total {platform_rate:.1%}: grow direct-order and "
            "private-domain channels to reduce platform dependence.",
        ))

    if net < 0:
        issues.append((
            2.0,
            f"Monthly net profit is negative ({net:,.0f}): prioritize cost restructuring and "
            "traffic growth before expanding the store.",
        ))

    safety = float(results["margin_of_safety"])
    if safety < BENCHMARK_MARGIN_OF_SAFETY:
        gap = (BENCHMARK_MARGIN_OF_SAFETY - safety) / BENCHMARK_MARGIN_OF_SAFETY
        issues.append((
            gap,
            f"Margin of safety is {safety:.1%} (benchmark >= {BENCHMARK_MARGIN_OF_SAFETY:.0%}): "
            "increase daily orders through exposure campaigns, combos and peak-hour promotions.",
        ))

    payback = float(results["payback_period_months"])
    if math.isinf(payback):
        issues.append((
            2.0,
            "The investment is never paid back under current assumptions: revisit the investment "
            "budget, pricing or cost structure.",
        ))
    elif payback > BENCHMARK_PAYBACK_MONTHS:
        gap = (payback - BENCHMARK_PAYBACK_MONTHS) / BENCHMARK_PAYBACK_MONTHS
        issues.append((
            gap,
            f"Payback period is {payback:.1f} months (benchmark <= {BENCHMARK_PAYBACK_MONTHS:.0f}): "
            "reduce initial investment or improve net profit per month.",
        ))

    if project.conversion_rate < BENCHMARK_CONVERSION:
        gap = (BENCHMARK_CONVERSION - project.conversion_rate) / BENCHMARK_CONVERSION
        issues.append((
            gap,
            f"In-store conversion is {project.conversion_rate:.1%}: improve menu presentation, "
            "set meal combinations and align the category mix with local demand.",
        ))

    if project.subsidy_rate > BENCHMARK_SUBSIDY:
        gap = (project.subsidy_rate - BENCHMARK_SUBSIDY) / BENCHMARK_SUBSIDY
        issues.append((
            gap,
            f"Platform subsidy of {project.subsidy_rate:.1%} erodes unit price: limit subsidy depth "
            "to the level that still delivers the price-elasticity uplift.",
        ))

    issues.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions.append(
            "All monitored metrics are within industry benchmarks; keep tracking orders, costs "
            "and conversion every month."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict[str, Any]:
    """Run one-factor sensitivity analysis and generate improvement suggestions.

    Each factor is increased by 10% and the change in monthly net profit is measured.

    Returns:
        dict with
            "suggestions": list[str] of data-driven improvement suggestions;
            "sensitivity_analysis": list of (factor name, change in monthly net profit)
                pairs sorted by absolute impact (largest first).
    """
    results = analysis_results if _is_complete(analysis_results) else analyze_costs_and_profits(
        project, predict_daily_orders(project)
    )
    base_net = float(results["net_profit"])

    sensitivity: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        current = float(getattr(project, factor))
        if current == 0:
            continue
        shocked = replace(project, **{factor: current * (1.0 + SENSITIVITY_SHOCK)})
        shocked_net = _net_profit_of(shocked)
        sensitivity.append((factor, round(shocked_net - base_net, 2)))
    sensitivity.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(project, results),
        "sensitivity_analysis": sensitivity,
    }
