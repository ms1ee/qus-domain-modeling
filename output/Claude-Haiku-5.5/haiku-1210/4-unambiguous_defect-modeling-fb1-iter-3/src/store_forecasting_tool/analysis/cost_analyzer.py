"""Cost structure, contribution margin, break-even, KPI and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.benchmarks import get_benchmark
from ..core.project_models import Project
from .prediction_engine import calculate_subsidized_price, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYS_BACK_MONTHS = 999.0

BULK_PURCHASE_MONTHLY_ORDERS = 9000
BULK_INGREDIENT_DISCOUNT = 0.05
DELIVERY_SUBSIDY_MONTHLY_ORDERS = 15000
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.02

SENSITIVITY_SHIFT = 0.10
SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
    "platform_subsidy_rate",
    "price_elasticity",
)
MAX_SUGGESTIONS = 5
CATEGORY_CONCENTRATION_LIMIT = 0.6


def get_effective_rates(project: Project, monthly_orders: float) -> Dict[str, float]:
    """Variable cost rates after tiered rules (bulk ingredient discount, delivery fee subsidy)."""
    ingredient = project.ingredient_cost_ratio
    platform_fee = project.platform_fee_rate
    if monthly_orders >= BULK_PURCHASE_MONTHLY_ORDERS:
        ingredient *= 1.0 - BULK_INGREDIENT_DISCOUNT
    if monthly_orders >= DELIVERY_SUBSIDY_MONTHLY_ORDERS:
        platform_fee = max(0.0, platform_fee - DELIVERY_SUBSIDY_FEE_REDUCTION)
    return {
        "ingredient": ingredient,
        "packaging": project.packaging_cost_ratio,
        "commission": project.commission_rate,
        "platform_fee": platform_fee,
    }


def fixed_cost_breakdown(project: Project) -> Dict[str, float]:
    """Monthly fixed costs including equipment depreciation."""
    return {
        "rent": project.monthly_rent,
        "depreciation": max(project.initial_investment, 0.0) / DEPRECIATION_MONTHS,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
    }


def total_fixed_costs(project: Project) -> float:
    return sum(fixed_cost_breakdown(project).values())


def unit_contribution(price: float, rates: Dict[str, float]) -> float:
    """Contribution per order after variable costs."""
    return price * (1.0 - sum(rates.values()))


def _cost_item(name: str, amount: float, behavior: str, category: str) -> Dict[str, object]:
    return {"name": name, "amount": amount, "cost_behavior": behavior, "cost_category": category}


def build_cost_items(project: Project, daily_orders: float) -> List[Dict[str, object]]:
    """Monthly cost items classified as fixed or variable."""
    price = calculate_subsidized_price(project)
    monthly_orders = max(daily_orders, 0.0) * DAYS_PER_MONTH
    rates = get_effective_rates(project, monthly_orders)
    revenue = monthly_orders * price
    fixed = fixed_cost_breakdown(project)
    return [
        _cost_item("Rent", fixed["rent"], "fixed", "occupancy"),
        _cost_item("Equipment depreciation", fixed["depreciation"], "fixed", "capital"),
        _cost_item("Core personnel salaries", fixed["labor"], "fixed", "personnel"),
        _cost_item("Promotional expenses", fixed["marketing"], "fixed", "promotion"),
        _cost_item("Ingredients", revenue * rates["ingredient"], "variable", "food_cost"),
        _cost_item("Packaging", revenue * rates["packaging"], "variable", "food_cost"),
        _cost_item("Commission", revenue * rates["commission"], "variable", "platform"),
        _cost_item("Platform fee", revenue * rates["platform_fee"], "variable", "platform"),
    ]


def monthly_net_profit_at(project: Project, daily_orders: float) -> float:
    """Monthly net profit for a given average daily order volume."""
    price = calculate_subsidized_price(project)
    monthly_orders = max(daily_orders, 0.0) * DAYS_PER_MONTH
    rates = get_effective_rates(project, monthly_orders)
    contribution = monthly_orders * unit_contribution(price, rates)
    return contribution - total_fixed_costs(project)


def break_even_daily_orders(project: Project, reference_daily_orders: float = 0.0) -> float:
    """Average daily orders at which monthly net profit is zero.

    Returns infinity when the contribution per order is not positive.
    """
    price = calculate_subsidized_price(project)
    rates = get_effective_rates(project, max(reference_daily_orders, 0.0) * DAYS_PER_MONTH)
    per_order = unit_contribution(price, rates)
    if per_order <= 0:
        return float("inf")
    return total_fixed_costs(project) / (per_order * DAYS_PER_MONTH)


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs: order volume, unit price, gross margin, net profit and payback."""
    daily = float(prediction_results["predicted_daily_orders"])
    price = calculate_subsidized_price(project)
    monthly_orders = daily * DAYS_PER_MONTH
    rates = get_effective_rates(project, monthly_orders)

    revenue = monthly_orders * price
    variable_costs = revenue * sum(rates.values())
    fixed_costs = total_fixed_costs(project)
    net_profit = revenue - variable_costs - fixed_costs

    cogs = revenue * (rates["ingredient"] + rates["packaging"])
    gross_profit_margin = (revenue - cogs) / revenue if revenue > 0 else 0.0

    investment = max(project.initial_investment, 0.0)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(investment / net_profit, NEVER_PAYS_BACK_MONTHS)
    else:
        payback = NEVER_PAYS_BACK_MONTHS

    return {
        "predicted_daily_orders": float(daily),
        "avg_item_price": float(price),
        "gross_profit_margin": float(gross_profit_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
    }


def _net_profit_with(project: Project, overrides: Dict[str, float]) -> float:
    variant = replace(project, **overrides)
    prediction = predict_daily_orders(variant)
    return analyze_costs_and_profits(variant, prediction)["net_profit"]


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _build_suggestions(project: Project, analysis_results: dict, impacts: List[Tuple[str, float]]) -> List[str]:
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    revenue = daily * DAYS_PER_MONTH * price
    net_profit = float(analysis_results["net_profit"])
    gross_margin = float(analysis_results["gross_profit_margin"])
    payback = float(analysis_results["payback_period_months"])

    issues: List[Tuple[float, str]] = []

    if net_profit <= 0:
        issues.append((2.0, "Net profit is negative: cut fixed costs (rent, labor, marketing) or raise "
                            "daily order volume before committing capital."))

    gm_bench = get_benchmark("gross_profit_margin")
    if gross_margin < gm_bench:
        issues.append(((gm_bench - gross_margin) / gm_bench,
                       f"Gross profit margin {_pct(gross_margin)} is below the {_pct(gm_bench)} benchmark: "
                       "renegotiate ingredient supply and tighten portion control."))

    if revenue > 0:
        ratio_checks = [
            ("ingredient_cost_ratio", project.ingredient_cost_ratio,
             "Ingredient cost ratio {actual} exceeds the {bench} benchmark: negotiate bulk purchasing and standardise recipes."),
            ("packaging_cost_ratio", project.packaging_cost_ratio,
             "Packaging cost ratio {actual} exceeds the {bench} benchmark: switch to lower-cost packaging suppliers."),
            ("labor_cost_ratio", project.monthly_labor_cost / revenue,
             "Labor cost ratio {actual} exceeds the {bench} benchmark: optimise shift scheduling and peak-hour staffing."),
            ("rent_cost_ratio", project.monthly_rent / revenue,
             "Rent cost ratio {actual} exceeds the {bench} benchmark: renegotiate the lease or review the site choice."),
            ("marketing_cost_ratio", project.monthly_marketing_cost / revenue,
             "Marketing cost ratio {actual} exceeds the {bench} benchmark: shift spend toward high-conversion channels."),
        ]
        for metric, actual, template in ratio_checks:
            bench = get_benchmark(metric)
            if actual > bench:
                issues.append(((actual - bench) / bench,
                               template.format(actual=_pct(actual), bench=_pct(bench))))

    conv_bench = get_benchmark("conversion_rate")
    if project.conversion_rate < conv_bench:
        issues.append(((conv_bench - project.conversion_rate) / conv_bench,
                       f"In-store conversion {_pct(project.conversion_rate)} is below the {_pct(conv_bench)} "
                       "benchmark: improve menu merchandising, signage and delivery photos."))

    payback_bench = get_benchmark("payback_period_months")
    if payback_bench < payback < NEVER_PAYS_BACK_MONTHS:
        issues.append(((payback - payback_bench) / payback_bench,
                       f"Payback of {payback:.1f} months exceeds the {payback_bench:.0f}-month benchmark: "
                       "lower the initial investment or increase order volume."))

    positive = [v for v in project.categories.values() if v > 0]
    total = sum(positive)
    if total > 0:
        top_share = max(positive) / total
        if top_share > CATEGORY_CONCENTRATION_LIMIT:
            issues.append((top_share - CATEGORY_CONCENTRATION_LIMIT + 0.1,
                           f"One category accounts for {_pct(top_share)} of sales: diversify the menu to "
                           "reduce dependence on a single category."))

    if not issues:
        driver = impacts[0][0] if impacts else "daily order volume"
        return [f"Key metrics meet the planning benchmarks; keep monitoring {driver}, "
                "the most sensitive driver of net profit."]

    issues.sort(key=lambda item: item[0], reverse=True)
    count = min(MAX_SUGGESTIONS, len(issues))
    return [text for _, text in issues[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and build improvement suggestions.

    Each factor is shifted by +/-10%; the impact is the average change in monthly
    net profit per 10% shift (signed, currency units).
    """
    impacts: List[Tuple[str, float]] = []
    for attr in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attr))
        if base_value == 0:
            impact = 0.0
        else:
            up = _net_profit_with(project, {attr: base_value * (1.0 + SENSITIVITY_SHIFT)})
            down = _net_profit_with(project, {attr: base_value * (1.0 - SENSITIVITY_SHIFT)})
            impact = (up - down) / 2.0
        if math.isnan(impact):
            impact = 0.0
        impacts.append((attr, float(impact)))

    impacts.sort(key=lambda pair: abs(pair[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
