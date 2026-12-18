"""Cost structure, contribution margin, break-even, profitability and sensitivity analysis."""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import category_match_score

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_SWING = 0.10

# Tiered cost structures: (threshold, discount/rebate rate), ascending thresholds.
INGREDIENT_BULK_TIERS: List[Tuple[float, float]] = [
    (0.0, 0.00),
    (150000.0, 0.03),   # monthly revenue threshold -> bulk purchase discount
    (300000.0, 0.05),
]
DELIVERY_SUBSIDY_TIERS: List[Tuple[float, float]] = [
    (0.0, 0.00),
    (200.0, 0.10),      # daily orders threshold -> platform fee rebate share
    (400.0, 0.20),
]

GROSS_MARGIN_BENCHMARK = (0.55, 0.70)
LABOR_SHARE_BENCHMARK = (0.20, 0.28)
RENT_SHARE_BENCHMARK = (0.06, 0.12)
PAYBACK_BENCHMARK_MONTHS = 24.0

SENSITIVITY_FACTORS = [
    ("Daily order volume", "orders"),
    ("Customer unit price", "price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
]


def _tier_rate(value: float, tiers: List[Tuple[float, float]]) -> float:
    rate = 0.0
    for threshold, tier_rate in sorted(tiers):
        if value >= threshold:
            rate = tier_rate
    return rate


def _params(project: Project, orders: float, price: float) -> Dict[str, float]:
    return {
        "orders": float(orders),
        "price": float(price),
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def _economics(p: Dict[str, float]) -> Dict[str, float]:
    """Monthly economics for given parameters (all amounts monthly unless noted)."""
    orders = max(0.0, p["orders"])
    price = max(0.0, p["price"])
    monthly_revenue = orders * price * DAYS_PER_MONTH

    ingredient_discount = _tier_rate(monthly_revenue, INGREDIENT_BULK_TIERS)
    rebate = _tier_rate(orders, DELIVERY_SUBSIDY_TIERS)
    ingredient_rate = p["ingredient_cost_ratio"] * (1.0 - ingredient_discount)
    platform_rate = p["platform_fee_rate"] * (1.0 - rebate)

    ingredient = monthly_revenue * ingredient_rate
    packaging = monthly_revenue * p["packaging_cost_ratio"]
    commission = monthly_revenue * p["commission_rate"]
    platform_fee = monthly_revenue * platform_rate
    variable_cost = ingredient + packaging + commission + platform_fee

    gross_profit = monthly_revenue - ingredient - packaging
    depreciation = p["initial_investment"] / DEPRECIATION_MONTHS
    rent = p["monthly_rent"]
    labor = p["monthly_labor_cost"]
    marketing = p["monthly_marketing_cost"]
    fixed_cost = rent + labor + marketing + depreciation

    contribution = monthly_revenue - variable_cost
    net_profit = contribution - fixed_cost

    variable_rate = ingredient_rate + p["packaging_cost_ratio"] + p["commission_rate"] + platform_rate
    unit_contribution = price * (1.0 - variable_rate)

    return {
        "monthly_revenue": monthly_revenue,
        "ingredient_discount_rate": ingredient_discount,
        "delivery_rebate_rate": rebate,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform_fee,
        "variable_cost": variable_cost,
        "gross_profit": gross_profit,
        "contribution": contribution,
        "depreciation": depreciation,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "fixed_cost": fixed_cost,
        "net_profit": net_profit,
        "unit_contribution": unit_contribution,
        "variable_rate": variable_rate,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Cost structure, profitability, payback and break-even analysis."""
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(
        prediction_results.get(
            "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)
        )
    )
    econ = _economics(_params(project, orders, price))

    monthly_revenue = econ["monthly_revenue"]
    gross_margin = econ["gross_profit"] / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = econ["net_profit"]
    investment = project.initial_investment
    if net_profit > 0:
        payback = investment / net_profit if investment > 0 else 0.0
    else:
        payback = -1.0  # sentinel: store does not pay back under current parameters

    unit_contribution = econ["unit_contribution"]
    contribution_ratio = unit_contribution / price if price > 0 else 0.0
    if unit_contribution > 0:
        break_even_orders = econ["fixed_cost"] / DAYS_PER_MONTH / unit_contribution
    else:
        break_even_orders = -1.0  # sentinel: break-even unreachable

    breakdown = {
        "ingredient": {"behavior": "variable", "monthly_amount": round(econ["ingredient"], 2)},
        "packaging": {"behavior": "variable", "monthly_amount": round(econ["packaging"], 2)},
        "commission": {"behavior": "variable", "monthly_amount": round(econ["commission"], 2)},
        "platform_fee": {"behavior": "variable", "monthly_amount": round(econ["platform_fee"], 2)},
        "rent": {"behavior": "fixed", "monthly_amount": round(econ["rent"], 2)},
        "labor": {"behavior": "fixed", "monthly_amount": round(econ["labor"], 2)},
        "marketing": {"behavior": "fixed", "monthly_amount": round(econ["marketing"], 2)},
        "depreciation": {"behavior": "fixed", "monthly_amount": round(econ["depreciation"], 2)},
    }

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(gross_margin, 4),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_gross_profit": round(econ["gross_profit"], 2),
        "monthly_net_profit": round(net_profit, 2),
        "unit_contribution": round(unit_contribution, 2),
        "contribution_margin_ratio": round(contribution_ratio, 4),
        "variable_cost_ratio": round(econ["variable_rate"], 4),
        "break_even_daily_orders": round(break_even_orders, 2),
        "fixed_monthly_cost": round(econ["fixed_cost"], 2),
        "ingredient_discount_rate": round(econ["ingredient_discount_rate"], 4),
        "delivery_rebate_rate": round(econ["delivery_rebate_rate"], 4),
        "cost_breakdown": breakdown,
    }


def _params_from_results(project: Project, results: dict) -> Dict[str, float]:
    orders = float(results.get("predicted_daily_orders", 0.0))
    price = float(results.get("avg_item_price", project.avg_item_price * (1.0 - project.subsidy_rate)))
    return _params(project, orders, price)


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net_profit = float(results.get("net_profit", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", -1.0))
    monthly_revenue = float(results.get("monthly_revenue", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", -1.0))
    breakdown = results.get("cost_breakdown", {})

    if net_profit < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net_profit:,.2f}); reduce fixed costs or raise order volume."
        )
    if gross_margin and not GROSS_MARGIN_BENCHMARK[0] <= gross_margin <= GROSS_MARGIN_BENCHMARK[1]:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} is outside the benchmark "
            f"{GROSS_MARGIN_BENCHMARK[0]:.0%}-{GROSS_MARGIN_BENCHMARK[1]:.0%}; review product pricing and ingredient costs."
        )
    if project.ingredient_cost_ratio > 0.35:
        suggestions.append("Ingredient cost ratio exceeds 35%; negotiate bulk purchasing or optimise the menu.")
    if monthly_revenue > 0:
        labor_share = float(breakdown.get("labor", {}).get("monthly_amount", 0.0)) / monthly_revenue
        rent_share = float(breakdown.get("rent", {}).get("monthly_amount", 0.0)) / monthly_revenue
        if labor_share > LABOR_SHARE_BENCHMARK[1]:
            suggestions.append(f"Labor cost is {labor_share:.1%} of revenue; optimise shift scheduling.")
        if rent_share > RENT_SHARE_BENCHMARK[1]:
            suggestions.append(f"Rent is {rent_share:.1%} of revenue; consider a lower-rent location.")
    if payback < 0:
        suggestions.append("The store does not pay back under current parameters.")
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month target."
        )
    if break_even > 0 and predicted < break_even:
        gap = (break_even - predicted) / predicted * 100 if predicted > 0 else 100.0
        suggestions.append(
            f"Forecast orders ({predicted:.1f}/day) are below break-even ({break_even:.1f}/day); "
            f"volume must rise about {gap:.0f}%."
        )
    if category_match_score(project.categories) < 0.5:
        suggestions.append("Category mix is concentrated; broaden the menu to lift in-store conversion.")
    if project.subsidy_rate > 0.10:
        suggestions.append("Platform subsidy is above 10%; reduce it to protect unit margins.")
    if ranking:
        suggestions.append(f"Most sensitive factor: {ranking[0][0]}; prioritise monitoring it.")
    if not suggestions:
        suggestions.append("Current parameters are within benchmarks; maintain operations and monitor monthly.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Sensitivity ranking (net profit swing for +/-10% changes) and improvement suggestions."""
    base = _params_from_results(project, analysis_results)
    ranking: List[Tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        upper = dict(base)
        lower = dict(base)
        upper[key] = base[key] * (1.0 + SENSITIVITY_SWING)
        lower[key] = base[key] * (1.0 - SENSITIVITY_SWING)
        swing = _economics(upper)["net_profit"] - _economics(lower)["net_profit"]
        ranking.append((label, round(float(swing), 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
