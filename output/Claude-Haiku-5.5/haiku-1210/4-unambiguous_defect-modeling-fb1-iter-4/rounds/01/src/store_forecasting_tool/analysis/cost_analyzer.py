"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10

# (orders per day threshold, rate, description)
INGREDIENT_TIER_RULES: Tuple[Tuple[float, float, str], ...] = (
    (500.0, 0.06, "Bulk purchasing: at least 500 orders/day earns a 6% ingredient discount"),
    (300.0, 0.03, "Bulk purchasing: at least 300 orders/day earns a 3% ingredient discount"),
)
DELIVERY_TIER_RULES: Tuple[Tuple[float, float, str], ...] = (
    (200.0, 0.01, "Delivery subsidy: at least 200 orders/day earns a 1pt platform fee rebate"),
)

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Exposure traffic"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity"),
    ("category_influence_factor", "Category influence factor"),
    ("initial_investment", "Initial investment"),
)

REQUIRED_METRIC_KEYS = (
    "predicted_daily_orders", "avg_item_price", "gross_profit_margin", "net_profit",
    "payback_period_months", "net_profit_margin", "monthly_revenue", "fixed_costs_monthly",
    "fixed_cost_breakdown", "variable_cost_per_order", "unit_contribution",
    "contribution_margin_rate", "break_even_orders_per_day", "break_even_revenue_per_day",
)


def _safe_div(numerator: float, denominator: float, default: float = 0.0) -> float:
    return numerator / denominator if denominator else default


def _tier(value: float, rules: Sequence[Tuple[float, float, str]]) -> Tuple[float, str]:
    for threshold, rate, description in sorted(rules, key=lambda r: r[0], reverse=True):
        if value >= threshold:
            return rate, description
    return 0.0, "No tier reached"


def _economics(project: Project, orders: float, unit_price: float) -> dict:
    """Compute unit economics, monthly profit and break-even for given volumes."""
    list_price = project.avg_item_price
    ingredient_rebate, ingredient_note = _tier(orders, INGREDIENT_TIER_RULES)
    delivery_rebate, delivery_note = _tier(orders, DELIVERY_TIER_RULES)

    ingredient_per_order = list_price * project.ingredient_cost_ratio * (1.0 - ingredient_rebate)
    packaging_per_order = list_price * project.packaging_cost_ratio
    commission_per_order = unit_price * project.commission_rate
    platform_per_order = unit_price * max(0.0, project.platform_fee_rate - delivery_rebate)
    variable_per_order = (ingredient_per_order + packaging_per_order
                          + commission_per_order + platform_per_order)
    unit_contribution = unit_price - variable_per_order
    contribution_margin_rate = _safe_div(unit_contribution, unit_price)

    daily_revenue = orders * unit_price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH

    fixed_breakdown = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    fixed_monthly = sum(fixed_breakdown.values())
    daily_fixed = fixed_monthly / DAYS_PER_MONTH
    variable_monthly = orders * variable_per_order * DAYS_PER_MONTH

    daily_gross_profit = orders * (unit_price - ingredient_per_order - packaging_per_order)
    gross_profit_margin = _safe_div(daily_gross_profit, daily_revenue)

    daily_profit = daily_revenue - orders * variable_per_order - daily_fixed
    monthly_net_profit = daily_profit * DAYS_PER_MONTH
    net_profit_margin = _safe_div(monthly_net_profit, monthly_revenue)

    if project.initial_investment <= 0:
        payback = 0.0
    elif monthly_net_profit > 0:
        payback = project.initial_investment / monthly_net_profit
    else:
        payback = math.inf

    if unit_contribution > 0:
        break_even_orders = daily_fixed / unit_contribution
        break_even_revenue = break_even_orders * unit_price
    else:
        break_even_orders = math.inf
        break_even_revenue = math.inf

    return {
        # Average item price of the project (list price), per the interface contract.
        "predicted_daily_orders": orders,
        "avg_item_price": list_price,
        "customer_unit_price": unit_price,
        "list_price": list_price,
        "ingredient_discount_rate": ingredient_rebate,
        "delivery_fee_rebate_rate": delivery_rebate,
        "tier_notes": [ingredient_note, delivery_note],
        "ingredient_cost_per_order": ingredient_per_order,
        "packaging_cost_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_fee_per_order": platform_per_order,
        "variable_cost_per_order": variable_per_order,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_margin_rate,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "fixed_cost_breakdown": fixed_breakdown,
        "fixed_costs_monthly": fixed_monthly,
        "variable_costs_monthly": variable_monthly,
        "cost_structure": {"fixed_monthly": fixed_monthly, "variable_monthly": variable_monthly},
        "gross_profit_margin": gross_profit_margin,
        "daily_profit": daily_profit,
        "net_profit": monthly_net_profit,
        "net_profit_margin": net_profit_margin,
        "payback_period_months": payback,
        "break_even_orders_per_day": break_even_orders,
        "break_even_revenue_per_day": break_even_revenue,
        "category_mix": dict(project.categories),
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze cost structure, contribution margin, profit and break-even.

    Key metrics: ``predicted_daily_orders``, ``avg_item_price`` (project average
    item price), ``gross_profit_margin``, ``net_profit`` (monthly),
    ``payback_period_months`` (``inf`` if the store never pays back).
    The customer unit price after subsidy is available as ``customer_unit_price``.
    """
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    default_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)
    unit_price = float(prediction_results.get("customer_unit_price", default_price))
    return _economics(project, orders, unit_price)


def _has_required_metrics(analysis_results: dict) -> bool:
    return all(key in analysis_results for key in REQUIRED_METRIC_KEYS)


def _evaluate(project: Project) -> dict:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _pct_change(new_value: float, base_value: float) -> float:
    if base_value == 0:
        return 0.0
    return (new_value - base_value) / abs(base_value) * 100.0


def _build_suggestions(project: Project, metrics: dict, sensitivity: List[Tuple[str, float]]) -> List[str]:
    """Build a data-driven list of improvement suggestions with an automatic count."""
    issues: List[Tuple[float, str]] = []
    monthly_revenue = metrics["monthly_revenue"]

    bench = BENCHMARKS["gross_profit_margin"].benchmark_value
    gpm = metrics["gross_profit_margin"]
    if gpm < bench:
        issues.append(((bench - gpm) / bench,
                       f"Gross profit margin {gpm:.1%} is below the {bench:.0%} benchmark: renegotiate "
                       f"ingredient and packaging costs, tighten portion control and review menu pricing."))

    bench = BENCHMARKS["ingredient_cost_ratio"].benchmark_value
    if project.ingredient_cost_ratio > bench:
        issues.append(((project.ingredient_cost_ratio - bench) / bench,
                       f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the {bench:.0%} "
                       f"benchmark: introduce bulk purchasing contracts and standardise recipes."))

    labor_ratio = project.monthly_labor_cost / monthly_revenue if monthly_revenue > 0 else 1.0
    bench = BENCHMARKS["labor_cost_ratio"].benchmark_value
    if labor_ratio > bench:
        issues.append(((labor_ratio - bench) / bench,
                       f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {bench:.0%}): optimise "
                       f"shift scheduling and cross-train core staff."))

    rent_ratio = project.monthly_rent / monthly_revenue if monthly_revenue > 0 else 1.0
    bench = BENCHMARKS["rent_cost_ratio"].benchmark_value
    if rent_ratio > bench:
        issues.append(((rent_ratio - bench) / bench,
                       f"Rent is {rent_ratio:.1%} of revenue (benchmark {bench:.0%}): negotiate rent-free "
                       f"periods or revenue-linked rent."))

    channel_ratio = project.commission_rate + project.platform_fee_rate
    if channel_ratio > 0.18:
        issues.append(((channel_ratio - 0.18) / 0.18,
                       f"Platform commission and fees total {channel_ratio:.1%} of price: shift part of "
                       f"online orders to the own app or membership channel."))

    bench = BENCHMARKS["conversion_rate"].benchmark_value
    if project.conversion_rate < bench:
        issues.append(((bench - project.conversion_rate) / bench,
                       f"In-store conversion {project.conversion_rate:.1%} is below the {bench:.0%} "
                       f"benchmark: improve menu layout, combo offers and storefront signage."))

    payback = metrics["payback_period_months"]
    bench = BENCHMARKS["payback_period_months"].benchmark_value
    if math.isinf(payback):
        issues.append((1.0, "The store never pays back under current assumptions: reduce the initial "
                            "investment or raise contribution per order."))
    elif payback > bench:
        issues.append(((payback - bench) / bench,
                       f"Payback period {payback:.1f} months exceeds the {bench:.0f}-month target: cut "
                       f"fit-out costs or improve margins."))

    bench = BENCHMARKS["net_profit_margin"].benchmark_value
    if metrics["net_profit_margin"] < bench:
        issues.append(((bench - metrics["net_profit_margin"]) / bench,
                       f"Net profit margin {metrics['net_profit_margin']:.1%} is below the {bench:.0%} "
                       f"benchmark: prioritise the highest-impact cost levers listed in the sensitivity analysis."))

    marketing_ratio = project.monthly_marketing_cost / monthly_revenue if monthly_revenue > 0 else 1.0
    if marketing_ratio > 0.05:
        issues.append(((marketing_ratio - 0.05) / 0.05,
                       f"Marketing spend is {marketing_ratio:.1%} of revenue: rebalance promotions toward "
                       f"high-conversion channels."))

    if project.platform_subsidy_rate > 0.10:
        issues.append(((project.platform_subsidy_rate - 0.10) / 0.10,
                       f"Platform subsidy rate {project.platform_subsidy_rate:.1%} is deep: cap the subsidy "
                       f"depth to protect unit price."))

    issues.sort(key=lambda item: item[0], reverse=True)
    target = max(2, min(5, len(issues)))
    chosen = [text for _, text in issues[:target]]
    for label, impact in sensitivity:
        if len(chosen) >= target:
            break
        chosen.append(f"Monitor {label}: a 10% change moves monthly net profit by {impact:+.1f}%.")
    if not chosen:
        chosen.append("Current parameters meet all benchmarks; keep monitoring monthly.")
    return chosen


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank input factors by their impact on monthly net profit and suggest actions.

    Returns ``{"suggestions": [...], "sensitivity_analysis": [(factor, pct_change), ...]}``
    where ``pct_change`` is the percentage change of net profit caused by a 10% increase
    in the factor, sorted by absolute impact.
    """
    metrics = analysis_results if _has_required_metrics(analysis_results) else _evaluate(project)
    base_net = float(metrics["net_profit"])

    impacts: List[Tuple[str, float]] = []
    for attr, label in SENSITIVITY_FACTORS:
        value = float(getattr(project, attr))
        if abs(value) < 1e-12:
            impact = 0.0
        else:
            changed = replace(project, **{attr: value * (1.0 + SENSITIVITY_STEP)})
            new_net = float(_evaluate(changed)["net_profit"])
            impact = _pct_change(new_net, base_net)
        impacts.append((f"{label} (+10%)", round(impact, 4)))

    sensitivity = sorted(impacts, key=lambda pair: abs(pair[1]), reverse=True)
    suggestions = _build_suggestions(project, metrics, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
