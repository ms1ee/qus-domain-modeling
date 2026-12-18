"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Tuple

from ..core.benchmarks import (
    BENCHMARKS,
    GROSS_MARGIN_BENCHMARK_PERCENT,
    PAYBACK_BENCHMARK_MONTHS,
    ingredient_tier_discount,
)
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
SENSITIVITY_STEP = 0.10

BREAK_EVEN_SCENARIOS: Tuple[Tuple[str, float], ...] = (
    ("Base case", 1.00),
    ("Price -5%", 0.95),
    ("Price -10%", 0.90),
)

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Average item price", "avg_item_price"),
    ("Daily customer traffic", "daily_customers"),
    ("In-store conversion rate", "conversion_rate"),
    ("Platform subsidy rate", "subsidy_rate"),
    ("Price elasticity", "price_elasticity"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
)


def _unit_variable_cost(project: Any, customer_price: float, discount_rate: float) -> float:
    """Variable cost per order: food cost (after tier discount), packaging and channel fees."""
    list_price = float(project.avg_item_price)
    food = list_price * (
        float(project.ingredient_cost_ratio) * (1.0 - discount_rate)
        + float(project.packaging_cost_ratio)
    )
    channel = float(customer_price) * (float(project.commission_rate) + float(project.platform_fee_rate))
    return food + channel


def _break_even_orders(fixed_monthly: float, unit_contribution: float) -> float:
    if unit_contribution <= 0:
        return math.inf
    return fixed_monthly / (DAYS_PER_MONTH * unit_contribution)


def _monthly_financials(project: Any, prediction: Dict[str, Any]) -> Dict[str, Any]:
    orders_day = float(prediction["predicted_daily_orders"])
    price = float(prediction["customer_unit_price"])
    list_price = float(project.avg_item_price)

    monthly_orders = orders_day * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    discount = ingredient_tier_discount(monthly_revenue)

    ingredients = monthly_orders * list_price * float(project.ingredient_cost_ratio) * (1.0 - discount)
    packaging = monthly_orders * list_price * float(project.packaging_cost_ratio)
    commissions = monthly_revenue * float(project.commission_rate)
    platform_fees = monthly_revenue * float(project.platform_fee_rate)
    variable_costs = {
        "ingredients": ingredients,
        "packaging": packaging,
        "commissions": commissions,
        "platform_fees": platform_fees,
    }

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": float(project.monthly_rent),
        "core_labor": float(project.monthly_labor_cost),
        "promotion": float(project.monthly_marketing_cost),
        "equipment_depreciation": depreciation,
    }

    variable_total = sum(variable_costs.values())
    fixed_total = sum(fixed_costs.values())
    gross_profit = monthly_revenue - ingredients - packaging
    net_profit = monthly_revenue - variable_total - fixed_total

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "ingredient_tier_discount": discount,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "monthly_gross_profit": gross_profit,
        "net_profit": net_profit,
    }


def analyze_costs_and_profits(project: Any, prediction_results: dict) -> dict:
    """Analyse cost structure and profitability for the predicted order volume."""
    fin = _monthly_financials(project, prediction_results)
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["customer_unit_price"])
    discount = fin["ingredient_tier_discount"]

    unit_variable = _unit_variable_cost(project, price, discount)
    unit_contribution = price - unit_variable
    fixed_total = fin["monthly_fixed_costs"]
    break_even = _break_even_orders(fixed_total, unit_contribution)

    scenarios: List[Dict[str, Any]] = []
    for label, factor in BREAK_EVEN_SCENARIOS:
        scenario_price = price * factor
        scenario_var = _unit_variable_cost(project, scenario_price, discount)
        scenario_contrib = scenario_price - scenario_var
        scenarios.append(
            {
                "scenario_name": label,
                "unit_price": scenario_price,
                "unit_contribution": scenario_contrib,
                "break_even_daily_orders": _break_even_orders(fixed_total, scenario_contrib),
            }
        )

    revenue = fin["monthly_revenue"]
    net_profit = fin["net_profit"]
    gross_profit_margin = (fin["monthly_gross_profit"] / revenue * 100.0) if revenue > 0 else 0.0
    net_margin = (net_profit / revenue * 100.0) if revenue > 0 else 0.0
    contribution_rate = (unit_contribution / price * 100.0) if price > 0 else 0.0

    if net_profit > 0:
        payback = float(project.initial_investment) / net_profit if project.initial_investment > 0 else 0.0
    else:
        payback = math.inf

    labor_ratio = (project.monthly_labor_cost / revenue) if revenue > 0 else 0.0
    rent_ratio = (project.monthly_rent / revenue) if revenue > 0 else 0.0

    kpis = [
        {"name": "Average daily orders", "value": orders, "unit": "orders/day"},
        {"name": "Customer unit price", "value": price, "unit": "CNY"},
        {"name": "Gross profit margin", "value": gross_profit_margin, "unit": "%"},
        {"name": "Net profit (monthly)", "value": net_profit, "unit": "CNY"},
        {"name": "Payback period", "value": payback, "unit": "months"},
        {"name": "Break-even daily orders", "value": break_even, "unit": "orders/day"},
    ]

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": price,
        "monthly_orders": fin["monthly_orders"],
        "monthly_revenue": revenue,
        "monthly_gross_profit": fin["monthly_gross_profit"],
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "monthly_variable_costs": fin["monthly_variable_costs"],
        "monthly_fixed_costs": fixed_total,
        "variable_costs": fin["variable_costs"],
        "fixed_costs": fin["fixed_costs"],
        "unit_variable_cost": unit_variable,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_rate,
        "ingredient_tier_discount": discount,
        "break_even_daily_orders": break_even,
        "break_even_scenarios": scenarios,
        "cost_ratios": {
            "labor_cost_ratio": labor_ratio,
            "rent_cost_ratio": rent_ratio,
        },
        "demand_curves": list(prediction_results.get("demand_curves", [])),
        "kpis": kpis,
    }


def _net_profit_for_project(project: Any) -> float:
    prediction = predict_daily_orders(project)
    return float(_monthly_financials(project, prediction)["net_profit"])


def _build_suggestions(project: Any, results: dict, sensitivity: List[Tuple[str, float]]) -> List[str]:
    candidates: List[str] = []

    gpm = float(results.get("gross_profit_margin", 0.0))
    if gpm < GROSS_MARGIN_BENCHMARK_PERCENT:
        candidates.append(
            f"Gross profit margin is {gpm:.1f}%, below the ~{GROSS_MARGIN_BENCHMARK_PERCENT:.0f}% "
            "benchmark: renegotiate ingredient supply contracts and re-engineer high-cost menu items."
        )

    ratios = results.get("cost_ratios", {})
    labor = float(ratios.get("labor_cost_ratio", 0.0))
    bench_labor = BENCHMARKS["labor_cost_ratio"]
    if labor > bench_labor.high:
        candidates.append(
            f"Labor cost takes {labor:.1%} of revenue (benchmark up to {bench_labor.high:.0%}): "
            "align staffing with the weekday/weekend/holiday demand curves to cut idle hours."
        )

    rent = float(ratios.get("rent_cost_ratio", 0.0))
    bench_rent = BENCHMARKS["rent_cost_ratio"]
    if rent > bench_rent.high:
        candidates.append(
            f"Rent takes {rent:.1%} of revenue (benchmark up to {bench_rent.high:.0%}): "
            "renegotiate the lease or evaluate a lower-cost location."
        )

    payback = float(results.get("payback_period_months", math.inf))
    if not math.isfinite(payback) or payback > PAYBACK_BENCHMARK_MONTHS:
        candidates.append(
            "Payback period exceeds the benchmark of "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f} months: increase daily orders through traffic-driving "
            "promotions or reduce the initial investment."
        )

    ing_bench = BENCHMARKS["ingredient_cost_ratio"]
    if float(project.ingredient_cost_ratio) > ing_bench.high:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} (benchmark up to "
            f"{ing_bench.high:.0%}): consolidate purchasing to reach the next ingredient discount tier."
        )

    channel = float(project.commission_rate) + float(project.platform_fee_rate)
    if channel > 0.15:
        candidates.append(
            f"Platform commission and fees total {channel:.1%} of revenue: grow private-domain "
            "and direct-ordering channels to reduce channel dependence."
        )

    if float(getattr(project, "subsidy_rate", 0.05)) > 0.05:
        candidates.append(
            f"Platform subsidy is {project.subsidy_rate:.1%} of the price: limit subsidy depth to "
            "campaign windows so that unit price erosion stays controlled."
        )

    if sensitivity:
        top_name, top_swing = sensitivity[0]
        candidates.append(
            f"The most sensitive driver is '{top_name}' (monthly net profit swing of "
            f"{top_swing:,.0f} CNY): place it at the top of the monthly review agenda."
        )

    generic = [
        "Review the category mix and shift proportions toward higher-margin categories.",
        "Track daily orders against the weekday, weekend and holiday demand curves and adjust promotions accordingly.",
        "Use tiered ingredient purchasing thresholds to unlock higher discounts as volume grows.",
        "Set up a monthly break-even review to compare actual orders against the break-even volume.",
    ]
    suggestions = candidates + generic
    return suggestions[:5]


def perform_sensitivity_analysis(project: Any, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and generate improvement suggestions.

    Each factor is moved by +/-10% and the swing in monthly net profit is recorded.
    """
    results: List[Tuple[str, float]] = []
    for label, attr in SENSITIVITY_FACTORS:
        base_value = getattr(project, attr)
        up = copy.deepcopy(project)
        down = copy.deepcopy(project)
        setattr(up, attr, float(base_value) * (1.0 + SENSITIVITY_STEP))
        setattr(down, attr, float(base_value) * (1.0 - SENSITIVITY_STEP))
        swing = abs(_net_profit_for_project(up) - _net_profit_for_project(down))
        results.append((label, round(swing, 2)))
    results.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, results)
    return {
        "sensitivity_analysis": results,
        "suggestions": suggestions,
        "base_net_profit": _net_profit_for_project(project),
    }
