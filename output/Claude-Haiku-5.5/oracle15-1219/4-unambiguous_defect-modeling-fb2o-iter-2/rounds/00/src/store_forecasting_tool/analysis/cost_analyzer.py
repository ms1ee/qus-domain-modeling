"""Cost structure, contribution margin, break-even, sensitivity and suggestions."""

from __future__ import annotations

import math
from typing import Any

from ..config import DAYS_PER_MONTH, DEPRECIATION_MONTHS
from ..core.benchmarks import BENCHMARKS

# (daily order threshold, ingredient discount rate) - bulk purchasing tiers
INGREDIENT_BULK_TIERS: list[tuple[float, float]] = [
    (0.0, 0.0), (300.0, 0.03), (600.0, 0.06), (1000.0, 0.08),
]
# (daily order threshold, monthly delivery subsidy income in CNY)
DELIVERY_SUBSIDY_TIERS: list[tuple[float, float]] = [
    (400.0, 1500.0), (700.0, 3000.0),
]
SENSITIVITY_SHIFT = 0.10
PAYBACK_TARGET_MONTHS = 36.0
RENT_RATIO_LIMIT = 0.15
LABOR_RATIO_LIMIT = 0.30

SENSITIVITY_FACTORS: list[tuple[str, str]] = [
    ("Average daily orders", "orders"),
    ("Customer unit price", "price"),
    ("Ingredient cost ratio", "ingredient_ratio"),
    ("Packaging cost ratio", "packaging_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
]

SUGGESTION_TEXT: dict[str, str] = {
    "Average daily orders": "Raise daily order volume through traffic-driving campaigns, delivery platform visibility and peak-hour capacity planning.",
    "Customer unit price": "Improve average ticket size through combo bundles, upselling and menu price reviews.",
    "Ingredient cost ratio": "Reduce ingredient cost through bulk purchasing agreements, menu engineering and waste control.",
    "Packaging cost ratio": "Cut packaging cost by standardizing packaging specifications and sourcing in bulk.",
    "Commission rate": "Renegotiate delivery platform commission rates or shift more traffic to direct channels.",
    "Platform fee rate": "Lower platform fees by optimizing the channel mix and using platform subsidy programs.",
    "Monthly rent": "Renegotiate the lease or review the rent-to-revenue ratio to lower fixed occupancy costs.",
    "Monthly labor cost": "Align staffing schedules with the demand curve to reduce labor cost.",
    "Monthly marketing cost": "Shift marketing spend toward high-return channels and measure campaign ROI.",
    "Initial investment": "Reduce upfront capital expenditure through equipment leasing or a phased fit-out.",
}


def _highest_tier(tiers: list[tuple[float, float]], volume: float) -> float:
    value = 0.0
    for threshold, tier_value in tiers:
        if volume >= threshold:
            value = tier_value
    return value


def _build_params(project: Any, orders: float, price: float) -> dict[str, float]:
    return {
        "orders": float(orders),
        "price": float(price),
        "ingredient_ratio": float(project.ingredient_cost_ratio),
        "packaging_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def _financials(p: dict[str, float]) -> dict[str, float]:
    orders = max(p["orders"], 0.0)
    price = p["price"]
    discount = _highest_tier(INGREDIENT_BULK_TIERS, orders)
    subsidy_income = _highest_tier(DELIVERY_SUBSIDY_TIERS, orders)

    ingredient_per_order = price * p["ingredient_ratio"] * (1.0 - discount)
    packaging_per_order = price * p["packaging_ratio"]
    commission_per_order = price * p["commission_rate"]
    platform_per_order = price * p["platform_fee_rate"]
    variable_per_order = (ingredient_per_order + packaging_per_order
                          + commission_per_order + platform_per_order)
    contribution_per_order = price - variable_per_order

    monthly_revenue = orders * price * DAYS_PER_MONTH
    monthly_ingredient = ingredient_per_order * orders * DAYS_PER_MONTH
    monthly_packaging = packaging_per_order * orders * DAYS_PER_MONTH
    monthly_variable = variable_per_order * orders * DAYS_PER_MONTH
    depreciation = p["initial_investment"] / DEPRECIATION_MONTHS
    monthly_fixed = p["monthly_rent"] + p["monthly_labor_cost"] + p["monthly_marketing_cost"] + depreciation

    monthly_net = monthly_revenue - monthly_variable - monthly_fixed + subsidy_income
    gross_margin = ((monthly_revenue - monthly_ingredient - monthly_packaging) / monthly_revenue
                    if monthly_revenue > 0 else 0.0)
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0

    return {
        "ingredient_discount_rate": discount,
        "subsidy_income_monthly": subsidy_income,
        "ingredient_per_order": ingredient_per_order,
        "packaging_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_per_order": platform_per_order,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_ingredient_cost": monthly_ingredient,
        "monthly_packaging_cost": monthly_packaging,
        "monthly_commission_cost": commission_per_order * orders * DAYS_PER_MONTH,
        "monthly_platform_fee": platform_per_order * orders * DAYS_PER_MONTH,
        "monthly_rent": p["monthly_rent"],
        "monthly_labor_cost": p["monthly_labor_cost"],
        "monthly_marketing_cost": p["monthly_marketing_cost"],
        "monthly_depreciation": depreciation,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_net_profit": monthly_net,
        "gross_profit_margin": gross_margin,
    }


def analyze_costs_and_profits(project: Any, prediction_results: dict) -> dict:
    orders = float(prediction_results["average_daily_orders"])
    price = float(prediction_results["customer_unit_price"])
    params = _build_params(project, orders, price)
    fin = _financials(params)

    net = fin["monthly_net_profit"]
    investment = float(project.initial_investment)
    payback = investment / net if net > 0 else math.inf

    cm = fin["contribution_per_order"]
    if cm > 0:
        break_even_orders = fin["monthly_fixed_costs"] / (cm * DAYS_PER_MONTH)
        break_even_revenue = break_even_orders * price * DAYS_PER_MONTH
    else:
        break_even_orders = math.inf
        break_even_revenue = math.inf

    influence = getattr(project, "category_influence", {}) or {}
    category_contributions = {
        name: {
            "proportion": float(ratio),
            "unit_contribution": round(cm * float(influence.get(name, 1.0)), 4),
        }
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": net,
        "payback_period_months": payback,
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_fixed_costs": fin["monthly_fixed_costs"],
        "monthly_variable_costs": fin["monthly_variable_costs"],
        "monthly_subsidy_income": fin["subsidy_income_monthly"],
        "ingredient_discount_rate": fin["ingredient_discount_rate"],
        "variable_cost_per_order": fin["variable_cost_per_order"],
        "contribution_per_order": cm,
        "contribution_margin_ratio": fin["contribution_margin_ratio"],
        "break_even_orders_per_day": break_even_orders,
        "break_even_revenue": break_even_revenue,
        "cost_breakdown": {
            "ingredient": fin["monthly_ingredient_cost"],
            "packaging": fin["monthly_packaging_cost"],
            "commission": fin["monthly_commission_cost"],
            "platform_fee": fin["monthly_platform_fee"],
            "rent": fin["monthly_rent"],
            "labor": fin["monthly_labor_cost"],
            "marketing": fin["monthly_marketing_cost"],
            "depreciation": fin["monthly_depreciation"],
        },
        "category_contributions": category_contributions,
        "prediction": prediction_results,
    }


def perform_sensitivity_analysis(project: Any, analysis_results: dict) -> dict:
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = _build_params(project, orders, price)
    fin = _financials(base)

    ranking: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up = dict(base)
        down = dict(base)
        up[key] = base[key] * (1.0 + SENSITIVITY_SHIFT)
        down[key] = base[key] * (1.0 - SENSITIVITY_SHIFT)
        net_up = _financials(up)["monthly_net_profit"]
        net_down = _financials(down)["monthly_net_profit"]
        score = abs(net_up - net_down) / 2.0
        ranking.append((label, round(float(score), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    # Candidate issues: (severity, suggestion text)
    issues: list[tuple[float, str]] = []

    for metric, label in (
        ("ingredient_cost_ratio", "Ingredient cost ratio"),
        ("packaging_cost_ratio", "Packaging cost ratio"),
        ("commission_rate", "Commission rate"),
        ("platform_fee_rate", "Platform fee rate"),
    ):
        bench = BENCHMARKS[metric]
        value = float(getattr(project, metric))
        if value > bench.maxValue:
            severity = (value - bench.maxValue) / bench.maxValue if bench.maxValue > 0 else value
            issues.append((severity, f"{label} {value:.1%} exceeds the industry upper bound "
                                     f"{bench.maxValue:.1%}. {SUGGESTION_TEXT[label]}"))

    conv_bench = BENCHMARKS["conversion_rate"]
    conversion = float(project.conversion_rate)
    if conversion < conv_bench.minValue:
        severity = (conv_bench.minValue - conversion) / conv_bench.minValue
        issues.append((severity, f"In-store conversion {conversion:.1%} is below the industry "
                                 f"minimum {conv_bench.minValue:.1%}. Improve table turnover, "
                                 f"menu presentation and service quality."))

    fin = _financials(base)
    net = fin["monthly_net_profit"]
    if net <= 0:
        issues.append((1.0 + abs(net) / max(fin["monthly_revenue"], 1.0),
                       f"Monthly net profit is {net:,.0f}; the store is not profitable under "
                       f"current assumptions."))

    cm = fin["contribution_per_order"]
    if cm > 0:
        be_orders = fin["monthly_fixed_costs"] / (cm * DAYS_PER_MONTH)
        if orders < be_orders:
            severity = (be_orders - orders) / be_orders if be_orders > 0 else 1.0
            issues.append((severity, f"Predicted orders ({orders:.1f}/day) are below the "
                                     f"break-even volume ({be_orders:.1f}/day). Increase "
                                     f"traffic and conversion or reduce fixed costs."))
    else:
        issues.append((1.0, "Contribution per order is non-positive; variable costs consume "
                            "the full price. Revise pricing or cost ratios."))

    investment = float(project.initial_investment)
    if investment > 0:
        payback = investment / net if net > 0 else math.inf
        if payback > PAYBACK_TARGET_MONTHS:
            severity = 0.5 if math.isinf(payback) else (payback - PAYBACK_TARGET_MONTHS) / PAYBACK_TARGET_MONTHS
            issues.append((severity, f"Payback period exceeds {PAYBACK_TARGET_MONTHS:.0f} months. "
                                     f"Reduce initial investment or raise monthly net profit."))

    revenue = fin["monthly_revenue"]
    if revenue > 0:
        rent_ratio = fin["monthly_rent"] / revenue
        if rent_ratio > RENT_RATIO_LIMIT:
            issues.append(((rent_ratio - RENT_RATIO_LIMIT) / RENT_RATIO_LIMIT,
                           f"Rent accounts for {rent_ratio:.1%} of revenue (limit "
                           f"{RENT_RATIO_LIMIT:.0%}). {SUGGESTION_TEXT['Monthly rent']}"))
        labor_ratio = fin["monthly_labor_cost"] / revenue
        if labor_ratio > LABOR_RATIO_LIMIT:
            issues.append(((labor_ratio - LABOR_RATIO_LIMIT) / LABOR_RATIO_LIMIT,
                           f"Labor cost accounts for {labor_ratio:.1%} of revenue (limit "
                           f"{LABOR_RATIO_LIMIT:.0%}). {SUGGESTION_TEXT['Monthly labor cost']}"))

    # Number of key improvement areas is driven by the number of triggered issues.
    n_areas = min(5, max(2, len(issues)))
    issues.sort(key=lambda item: item[0], reverse=True)
    suggestions: list[str] = [text for _, text in issues[:n_areas]]

    # Fill any remaining slots with the most sensitive factors.
    for factor_name, _score in ranking:
        if len(suggestions) >= n_areas:
            break
        text = SUGGESTION_TEXT.get(factor_name)
        if text and text not in suggestions:
            suggestions.append(text)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": [(name, float(score)) for name, score in ranking],
    }
