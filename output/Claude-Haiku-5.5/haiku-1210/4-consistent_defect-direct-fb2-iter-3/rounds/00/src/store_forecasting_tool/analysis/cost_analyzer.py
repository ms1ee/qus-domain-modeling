"""Cost structure analysis, profit and break-even analysis, sensitivity and suggestions."""

from __future__ import annotations

import dataclasses
import math
from typing import Dict, List, Tuple

from ..core.project_models import FACTOR_LABELS, SENSITIVITY_FACTORS, Project
from .prediction_engine import category_shares, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10
GROSS_MARGIN_BENCHMARK = 0.60
LABOR_SHARE_BENCHMARK = 0.25
RENT_SHARE_BENCHMARK = 0.12
MARKETING_SHARE_BENCHMARK = 0.08
PAYBACK_BENCHMARK_MONTHS = 24.0
SUBSIDY_WARNING_RATE = 0.10

# Tiered cost structure: (orders/day threshold, discount on ingredient cost), highest first.
BULK_INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((300.0, 0.05), (200.0, 0.02))
# Delivery subsidy: platform fee reduced once the threshold is reached.
DELIVERY_SUBSIDY_THRESHOLD = 250.0
DELIVERY_SUBSIDY_REDUCTION = 0.20

_SUGGESTION_KEYS = (
    "gross_profit_margin",
    "monthly_revenue",
    "fixed_cost_items",
    "payback_period_months",
    "break_even_orders_per_day",
    "predicted_daily_orders",
)


def _effective_ratios(project: Project, orders: float):
    ingredient = float(project.ingredient_cost_ratio)
    packaging = float(project.packaging_cost_ratio)
    commission = float(project.commission_rate)
    platform = float(project.platform_fee_rate)
    tiers: List[str] = []

    for threshold, discount in BULK_INGREDIENT_TIERS:
        if orders >= threshold:
            ingredient *= 1.0 - discount
            tiers.append(
                f"Bulk ingredient purchasing: {discount:.0%} off ingredient cost "
                f"(orders >= {threshold:g}/day)"
            )
            break

    if orders >= DELIVERY_SUBSIDY_THRESHOLD:
        platform *= 1.0 - DELIVERY_SUBSIDY_REDUCTION
        tiers.append(
            f"Delivery subsidy: platform fee reduced by {DELIVERY_SUBSIDY_REDUCTION:.0%} "
            f"(orders >= {DELIVERY_SUBSIDY_THRESHOLD:g}/day)"
        )
    return ingredient, packaging, commission, platform, tiers


def _financials(project: Project, orders: float, price: float) -> Dict[str, object]:
    ingredient, packaging, commission, platform, tiers = _effective_ratios(project, orders)
    variable_ratio = ingredient + packaging + commission + platform

    monthly_revenue = orders * price * DAYS_PER_MONTH
    monthly_cogs = monthly_revenue * (ingredient + packaging)
    monthly_variable = monthly_revenue * variable_ratio

    investment = max(0.0, float(project.initial_investment))
    fixed_items = {
        "Rent": max(0.0, float(project.monthly_rent)),
        "Core personnel salaries": max(0.0, float(project.monthly_labor_cost)),
        "Promotional expenses": max(0.0, float(project.monthly_marketing_cost)),
        "Equipment depreciation": investment / DEPRECIATION_MONTHS,
    }
    fixed_total = sum(fixed_items.values())

    net_profit = monthly_revenue - monthly_variable - fixed_total
    gross_margin = (
        (monthly_revenue - monthly_cogs) / monthly_revenue if monthly_revenue > 0 else 0.0
    )

    contribution = price * (1.0 - variable_ratio)
    if contribution > 0:
        break_even = fixed_total / (contribution * DAYS_PER_MONTH)
    else:
        break_even = math.inf

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = math.inf

    shares = category_shares(project.categories)
    category_contribution = [
        (name, share, share * contribution)
        for name, share in sorted(shares.items(), key=lambda kv: kv[1], reverse=True)
    ]

    return {
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_items": fixed_items,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
        "payback": payback,
        "contribution_per_order": contribution,
        "variable_cost_ratio": variable_ratio,
        "break_even_orders_per_day": break_even,
        "applied_cost_tiers": tiers,
        "category_contribution": category_contribution,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, object]) -> Dict[str, object]:
    """Compute key profitability indicators from the forecast.

    Returned values are never None. A store that never pays back reports
    payback_period_months as float('inf').
    """
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    default_price = float(project.avg_item_price) * (1.0 - float(project.subsidy_rate))
    price = float(prediction_results.get("customer_unit_price", default_price))

    fin = _financials(project, orders, price)
    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "list_item_price": float(project.avg_item_price),
        "gross_profit_margin": fin["gross_margin"],
        "net_profit": fin["net_profit"],
        "payback_period_months": fin["payback"],
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_variable_costs": fin["monthly_variable_costs"],
        "monthly_fixed_costs": fin["monthly_fixed_costs"],
        "fixed_cost_items": fin["fixed_cost_items"],
        "contribution_per_order": fin["contribution_per_order"],
        "variable_cost_ratio": fin["variable_cost_ratio"],
        "break_even_orders_per_day": fin["break_even_orders_per_day"],
        "applied_cost_tiers": fin["applied_cost_tiers"],
        "category_contribution": fin["category_contribution"],
    }


def _full_analysis(project: Project) -> Dict[str, object]:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _net_profit_for(project: Project) -> float:
    return float(_full_analysis(project)["net_profit"])


def _perturbed(project: Project, factor: str) -> Project:
    value = float(getattr(project, factor))
    return dataclasses.replace(project, **{factor: value * (1.0 + SENSITIVITY_STEP)})


def _build_suggestions(project: Project, base: Dict[str, object],
                       sensitivity: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(base["monthly_revenue"])
    items = base["fixed_cost_items"]

    def share(value: float) -> float:
        return value / revenue if revenue > 0 else 0.0

    gross_margin = float(base["gross_profit_margin"])
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin is {gross_margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} "
            "benchmark: renegotiate ingredient supply terms, tighten portion control and reduce waste."
        )

    labor_share = share(float(items["Core personnel salaries"]))
    if labor_share > LABOR_SHARE_BENCHMARK:
        suggestions.append(
            f"Core labor cost is {labor_share:.1%} of revenue (benchmark <= {LABOR_SHARE_BENCHMARK:.0%}): "
            "optimise shift scheduling and cross-train staff for peak hours."
        )

    rent_share = share(float(items["Rent"]))
    if rent_share > RENT_SHARE_BENCHMARK:
        suggestions.append(
            f"Rent is {rent_share:.1%} of revenue (benchmark <= {RENT_SHARE_BENCHMARK:.0%}): "
            "renegotiate the lease or consider a smaller or lower-cost location."
        )

    marketing_share = share(float(items["Promotional expenses"]))
    if marketing_share > MARKETING_SHARE_BENCHMARK:
        suggestions.append(
            f"Promotional spend is {marketing_share:.1%} of revenue (benchmark <= {MARKETING_SHARE_BENCHMARK:.0%}): "
            "shift toward low-cost channels and measure return on each campaign."
        )

    payback = float(base["payback_period_months"])
    if not math.isfinite(payback):
        suggestions.append(
            "The store does not pay back its investment under current assumptions: "
            "raise order volume or reduce fixed costs before committing capital."
        )
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period is {payback:.1f} months, above the {PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark: "
            "review investment scope and cost structure."
        )

    orders = float(base["predicted_daily_orders"])
    break_even = float(base["break_even_orders_per_day"])
    if math.isfinite(break_even) and orders > 0 and break_even > 0.8 * orders:
        suggestions.append(
            f"Break-even requires {break_even:.1f} orders/day against a forecast of {orders:.1f}: "
            "build traffic and conversion to widen the safety margin."
        )

    if project.subsidy_rate > SUBSIDY_WARNING_RATE:
        suggestions.append(
            f"Platform subsidy of {project.subsidy_rate:.1%} dilutes unit price heavily: "
            "limit subsidy campaigns to peak periods."
        )

    if sensitivity:
        top_factor, top_impact = max(sensitivity, key=lambda p: abs(p[1]))
        suggestions.append(
            f"Net profit is most sensitive to {FACTOR_LABELS.get(top_factor, top_factor)} "
            f"(a 10% change moves monthly net profit by {top_impact:,.2f}): "
            "give this parameter priority in planning and monitoring."
        )

    fillers = [
        "Monitor weekday, weekend and holiday order curves to align staffing and inventory.",
        "Review platform subsidy and promotion spend against the incremental orders they generate.",
        "Benchmark the category mix and shift share toward high-contribution categories.",
        "Track daily order volume against the break-even threshold every week.",
    ]
    for filler in fillers:
        if len(suggestions) >= 3:
            break
        suggestions.append(filler)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, object]) -> Dict[str, object]:
    """Rank parameters by the impact of a +10% change on monthly net profit.

    Returns:
        {"suggestions": list[str] (3-5 items),
         "sensitivity_analysis": list of (factor name, impact) sorted by |impact| desc}
    """
    base_net = _net_profit_for(project)
    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        perturbed = _perturbed(project, factor)
        delta = _net_profit_for(perturbed) - base_net
        impacts.append((factor, round(delta, 2)))
    impacts.sort(key=lambda pair: abs(pair[1]), reverse=True)

    if all(key in analysis_results for key in _SUGGESTION_KEYS):
        base = analysis_results
    else:
        base = _full_analysis(project)

    return {
        "suggestions": _build_suggestions(project, base, impacts),
        "sensitivity_analysis": impacts,
    }
