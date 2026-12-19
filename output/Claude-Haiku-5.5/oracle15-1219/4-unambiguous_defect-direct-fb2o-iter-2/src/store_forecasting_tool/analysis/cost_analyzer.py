"""Cost structure, contribution margin, break-even, profitability and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.benchmarks import BENCHMARKS
from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
INGREDIENT_DISCOUNT_TIERS = ((200000.0, 0.10), (100000.0, 0.05))
PLATFORM_FEE_TIERS = ((100.0, 0.20),)
MAX_SUGGESTIONS = 5
SENSITIVITY_STEP = 0.10


def _ingredient_discount(monthly_revenue: float) -> float:
    for threshold, discount in INGREDIENT_DISCOUNT_TIERS:
        if monthly_revenue >= threshold:
            return discount
    return 0.0


def _platform_reduction(daily_orders: float) -> float:
    for threshold, reduction in PLATFORM_FEE_TIERS:
        if daily_orders >= threshold:
            return reduction
    return 0.0


def format_metric(value: float, fmt: str) -> str:
    """Format a metric for display; infinite values read as 'not reached'."""
    if value is None:
        return "N/A"
    if math.isinf(value):
        return "not reached"
    if fmt == "pct":
        return f"{value:.1%}"
    if fmt == "months":
        return f"{value:.1f} months"
    return f"{value:,.2f}"


def get_cost_breakdown(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Compute monthly cost structure, margins and break-even for a given volume and price."""
    daily_orders = max(0.0, float(daily_orders))
    unit_price = max(0.0, float(unit_price))

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price

    ingredient_discount = _ingredient_discount(monthly_revenue)
    platform_reduction = _platform_reduction(daily_orders)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_fee_rate = project.platform_fee_rate * (1.0 - platform_reduction)

    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * project.packaging_cost_ratio
    commission_cost = monthly_revenue * project.commission_rate
    platform_fee_cost = monthly_revenue * platform_fee_rate
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_cost = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost + depreciation

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    net_profit = monthly_revenue - variable_cost - fixed_cost
    cash_flow = net_profit + depreciation

    unit_variable_cost = unit_price * (
        ingredient_ratio + project.packaging_cost_ratio + project.commission_rate + platform_fee_rate
    )
    contribution_per_order = unit_price - unit_variable_cost
    if contribution_per_order > 0:
        break_even_daily = fixed_cost / contribution_per_order / DAYS_PER_MONTH
    else:
        break_even_daily = math.inf

    positive_ratios = {k: v for k, v in (project.categories or {}).items() if v > 0}
    total_ratio = sum(positive_ratios.values())
    category_contribution = {}
    for name, ratio in positive_ratios.items():
        share = ratio / total_ratio if total_ratio > 0 else 0.0
        category_contribution[name] = monthly_orders * share * contribution_per_order

    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    return {
        "daily_orders": daily_orders,
        "unit_price": unit_price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_discount": ingredient_discount,
        "platform_fee_reduction": platform_reduction,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "variable_cost": variable_cost,
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
        "fixed_monthly_cost": fixed_cost,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "cash_flow_monthly": cash_flow,
        "unit_variable_cost": unit_variable_cost,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "category_monthly_contribution": category_contribution,
    }


def calculate_payback_months(project: Project, breakdown: Dict[str, Any]) -> float:
    """Months to recover the initial investment from monthly cash flow (inf if never)."""
    cash_flow = breakdown["cash_flow_monthly"]
    if cash_flow > 0:
        return project.initial_investment / cash_flow
    return math.inf


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse costs, margins, profit and payback for predicted order volumes."""
    daily = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results["customer_unit_price"])
    breakdown = get_cost_breakdown(project, daily, unit_price)
    payback = calculate_payback_months(project, breakdown)

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": unit_price,
        "gross_profit_margin": breakdown["gross_profit_margin"],
        "net_profit": breakdown["net_profit"],
        "payback_period_months": payback,
        "net_profit_margin": breakdown["net_profit_margin"],
        "monthly_revenue": breakdown["monthly_revenue"],
        "fixed_monthly_cost": breakdown["fixed_monthly_cost"],
        "variable_cost_per_order": breakdown["unit_variable_cost"],
        "contribution_per_order": breakdown["contribution_per_order"],
        "break_even_daily_orders": breakdown["break_even_daily_orders"],
        "category_monthly_contribution": breakdown["category_monthly_contribution"],
        "cost_breakdown": breakdown,
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by impact of a +10% change and produce data-driven suggestions."""
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = get_cost_breakdown(project, daily, price)
    base_profit = base["net_profit"]

    drivers = [
        ("avg_item_price", "price"),
        ("daily_orders", "orders"),
        ("ingredient_cost_ratio", "ingredient_cost_ratio"),
        ("packaging_cost_ratio", "packaging_cost_ratio"),
        ("commission_rate", "commission_rate"),
        ("platform_fee_rate", "platform_fee_rate"),
        ("monthly_rent", "monthly_rent"),
        ("monthly_labor_cost", "monthly_labor_cost"),
        ("monthly_marketing_cost", "monthly_marketing_cost"),
    ]

    sensitivity: List[Tuple[str, float]] = []
    for label, attr in drivers:
        new_project, new_daily, new_price = project, daily, price
        if attr == "price":
            new_price = price * (1.0 + SENSITIVITY_STEP)
        elif attr == "orders":
            new_daily = daily * (1.0 + SENSITIVITY_STEP)
        else:
            new_project = replace(project, **{attr: getattr(project, attr) * (1.0 + SENSITIVITY_STEP)})
        profit = get_cost_breakdown(new_project, new_daily, new_price)["net_profit"]
        sensitivity.append((label, round(profit - base_profit, 2)))
    sensitivity.sort(key=lambda item: abs(item[1]), reverse=True)

    payback = calculate_payback_months(project, base)
    revenue = base["monthly_revenue"]
    values: Dict[str, float] = {
        "conversion_rate": project.conversion_rate,
        "payback_period_months": payback,
    }
    if revenue > 0:
        values.update({
            "gross_profit_margin": base["gross_profit_margin"],
            "net_profit_margin": base["net_profit_margin"],
            "ingredient_cost_ratio": base["ingredient_cost"] / revenue,
            "labor_cost_ratio": project.monthly_labor_cost / revenue,
            "rent_cost_ratio": project.monthly_rent / revenue,
            "marketing_cost_ratio": project.monthly_marketing_cost / revenue,
            "channel_fee_ratio": (base["commission_cost"] + base["platform_fee_cost"]) / revenue,
        })

    gaps: List[Dict[str, Any]] = []
    for metric, value in values.items():
        spec = BENCHMARKS[metric]
        fmt = spec["format"]
        if "min" in spec and value < spec["min"]:
            bench = spec["min"]
            severity = (bench - value) / bench if bench else 1.0
            relation = "at least"
        elif "max" in spec and (math.isinf(value) or value > spec["max"]):
            bench = spec["max"]
            severity = 10.0 if math.isinf(value) else (value - bench) / bench if bench else 1.0
            relation = "at most"
        else:
            continue
        text = (
            f"{spec['label']} is {format_metric(value, fmt)} against a benchmark of {relation} "
            f"{format_metric(bench, fmt)}; {spec['advice']}."
        )
        gaps.append({
            "metric": metric,
            "label": spec["label"],
            "value": value,
            "benchmark": bench,
            "severity": severity,
            "text": text,
        })
    gaps.sort(key=lambda g: g["severity"], reverse=True)

    suggestions = [g["text"][0].upper() + g["text"][1:] for g in gaps[:MAX_SUGGESTIONS]]
    if base["net_profit"] < 0 and not any(g["metric"] == "net_profit_margin" for g in gaps):
        suggestions.insert(0, "Net profit is negative; the store does not cover its costs at forecast volume.")
    if sensitivity and len(suggestions) < MAX_SUGGESTIONS:
        top_label, top_impact = sensitivity[0]
        suggestions.append(
            f"Prioritise {top_label}: a 10% change moves monthly net profit by {top_impact:+,.2f}, "
            "the largest lever in the sensitivity ranking."
        )
    if not suggestions:
        suggestions = [
            "All key indicators meet industry benchmarks; maintain current operating discipline "
            "and monitor performance monthly."
        ]

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": sensitivity,
        "benchmark_gaps": gaps,
    }
