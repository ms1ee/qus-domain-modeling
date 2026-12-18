"""Cost structure, break-even, profitability and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..core.project_models import INDUSTRY_BENCHMARKS, Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_DELTA = 0.10
SUGGESTION_LIMIT = 3

# Tiered cost structure: higher monthly volume unlocks bulk ingredient discounts and delivery subsidies.
COST_TIERS = (
    {"name": "Base", "min_monthly_orders": 0, "ingredient_discount": 0.0, "delivery_subsidy_per_order": 0.0},
    {"name": "Bulk purchasing", "min_monthly_orders": 6000, "ingredient_discount": 0.03, "delivery_subsidy_per_order": 0.0},
    {"name": "Volume partner", "min_monthly_orders": 9000, "ingredient_discount": 0.05, "delivery_subsidy_per_order": 0.5},
)

# (keywords, relative price index, ingredient cost multiplier)
CATEGORY_PROFILES = (
    (("combo", "set", "meal"), 1.25, 1.00),
    (("staple", "main", "rice", "noodle"), 1.10, 1.05),
    (("drink", "beverage", "tea", "coffee"), 0.55, 0.80),
    (("dessert", "sweet"), 0.70, 0.90),
    (("snack", "side"), 0.75, 0.95),
)

SENSITIVITY_FACTORS = (
    ("Daily customers (exposure)", "daily_customers"),
    ("In-store conversion rate", "conversion_rate"),
    ("Average item price", "avg_item_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Platform subsidy rate", "platform_subsidy_rate"),
    ("Price elasticity", "price_elasticity"),
    ("Category influence factor", "category_influence_factor"),
)


def _select_tier(monthly_orders: float) -> dict:
    chosen = COST_TIERS[0]
    for tier in COST_TIERS:
        if monthly_orders >= tier["min_monthly_orders"]:
            chosen = tier
    return chosen


def _category_profile(name: str) -> tuple[float, float]:
    key = name.lower()
    for keywords, price_index, ingredient_mult in CATEGORY_PROFILES:
        if any(keyword in key for keyword in keywords):
            return price_index, ingredient_mult
    return 1.0, 1.0


def _payback_months(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return math.inf
    return investment / net_profit


def category_contributions(project: Project, price: float, ingredient_ratio: float) -> list[dict]:
    """Unit price and unit contribution for each menu category."""
    other_ratio = project.packaging_cost_ratio + project.commission_rate + project.platform_fee_rate
    total = sum(project.categories.values()) or 1.0
    shares = {name: ratio / total for name, ratio in project.categories.items()}
    profiles = {name: _category_profile(name) for name in project.categories}
    weighted = sum(shares[n] * profiles[n][0] for n in shares) or 1.0
    rows = []
    for name in project.categories:
        price_index, ingredient_mult = profiles[name]
        unit_price = price * price_index / weighted
        cost_ratio = min(1.0, ingredient_ratio * ingredient_mult + other_ratio)
        rows.append(
            {
                "category": name,
                "share": shares[name],
                "unit_price": unit_price,
                "unit_contribution": unit_price * (1.0 - cost_ratio),
                "contribution_margin": 1.0 - cost_ratio,
            }
        )
    return rows


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly P&L, gross margin, payback, break-even and cost structure."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(
        prediction_results.get("effective_price", project.avg_item_price * (1.0 - project.platform_subsidy_rate))
    )
    monthly_orders = daily_orders * DAYS_PER_MONTH
    tier = _select_tier(monthly_orders)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - tier["ingredient_discount"])
    revenue = monthly_orders * price
    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * project.packaging_cost_ratio
    commission_cost = revenue * project.commission_rate
    platform_cost = revenue * project.platform_fee_rate
    delivery_income = monthly_orders * tier["delivery_subsidy_per_order"]
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost

    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost
    fixed_cost = rent + labor + marketing + depreciation
    gross_profit = revenue - ingredient_cost - packaging_cost + delivery_income
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue + delivery_income - variable_cost - fixed_cost
    payback = _payback_months(project.initial_investment, net_profit)

    base_variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    variable_per_order = price * base_variable_ratio
    contribution_per_order = price - variable_per_order
    contribution_margin_ratio = contribution_per_order / price if price > 0 else 0.0
    if contribution_per_order > 0:
        break_even_monthly = fixed_cost / contribution_per_order
    else:
        break_even_monthly = math.inf
    break_even_daily = break_even_monthly / DAYS_PER_MONTH
    if daily_orders > 0 and math.isfinite(break_even_daily):
        safety_margin = 1.0 - break_even_daily / daily_orders
    else:
        safety_margin = 0.0

    def ratio(value: float) -> float:
        return value / revenue if revenue > 0 else 0.0

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "annual_net_profit": net_profit * 12,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_gross_profit": gross_profit,
        "monthly_variable_cost": variable_cost,
        "fixed_monthly_cost": fixed_cost,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
        "safety_margin": safety_margin,
        "tier_name": tier["name"],
        "monthly_cost_breakdown": {
            "ingredient": ingredient_cost,
            "packaging": packaging_cost,
            "commission": commission_cost,
            "platform_fee": platform_cost,
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
            "depreciation": depreciation,
            "delivery_subsidy_income": delivery_income,
        },
        "labor_cost_ratio": ratio(labor),
        "rent_cost_ratio": ratio(rent),
        "marketing_cost_ratio": ratio(marketing),
        "channel_cost_ratio": ratio(commission_cost + platform_cost),
        "category_contribution": category_contributions(project, price, ingredient_ratio),
        "subsidy_rate": float(prediction_results.get("subsidy_rate", project.platform_subsidy_rate)),
        "fluctuation_curve": dict(prediction_results.get("fluctuation_curve", {})),
        "fluctuation_factors": dict(prediction_results.get("fluctuation_factors", {})),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(results: dict, ranking: list[tuple[str, float]]) -> list[str]:
    issues: list[tuple[float, str]] = []

    net = float(results.get("net_profit", 0.0))
    revenue = float(results.get("monthly_revenue", 0.0))
    if net < 0:
        severity = 1.0 + (abs(net) / revenue if revenue > 0 else 1.0)
        issues.append(
            (
                severity,
                f"The store is loss-making (monthly net profit {net:,.0f} CNY). Prioritise breaking even "
                "by raising daily orders or the average item price, or by cutting fixed costs.",
            )
        )

    gross = float(results.get("gross_profit_margin", 0.0))
    low, _ = INDUSTRY_BENCHMARKS["gross_profit_margin"]
    if gross < low:
        issues.append(
            (
                low - gross,
                f"Gross profit margin {gross:.1%} is below the {low:.0%} benchmark. Review ingredient "
                "purchasing, portion control and menu pricing.",
            )
        )

    labor = float(results.get("labor_cost_ratio", 0.0))
    _, high = INDUSTRY_BENCHMARKS["labor_cost_ratio"]
    if labor > high:
        issues.append(
            (
                labor - high,
                f"Labor cost is {labor:.1%} of revenue, above the {high:.0%} benchmark. Optimise shift "
                "scheduling and core staffing levels.",
            )
        )

    rent = float(results.get("rent_cost_ratio", 0.0))
    _, high = INDUSTRY_BENCHMARKS["rent_cost_ratio"]
    if rent > high:
        issues.append(
            (
                rent - high,
                f"Rent is {rent:.1%} of revenue, above the {high:.0%} benchmark. Consider renegotiating "
                "the lease or improving the sales density of the site.",
            )
        )

    marketing = float(results.get("marketing_cost_ratio", 0.0))
    _, high = INDUSTRY_BENCHMARKS["marketing_cost_ratio"]
    if marketing > high:
        issues.append(
            (
                marketing - high,
                f"Marketing spend is {marketing:.1%} of revenue, above the {high:.0%} benchmark. Shift "
                "budget toward the highest-return promotion channels.",
            )
        )

    channel = float(results.get("channel_cost_ratio", 0.0))
    _, high = INDUSTRY_BENCHMARKS["channel_cost_ratio"]
    if channel > high:
        issues.append(
            (
                channel - high,
                f"Commission and platform fees are {channel:.1%} of revenue. Grow private-domain and "
                "self-pickup orders to reduce channel dependence.",
            )
        )

    payback = float(results.get("payback_period_months", 0.0))
    _, payback_high = INDUSTRY_BENCHMARKS["payback_period_months"]
    if not math.isfinite(payback):
        issues.append((1.0, "The investment is never recovered at current volumes. Revisit the volume forecast and cost base."))
    elif payback > payback_high:
        issues.append(
            (
                (payback - payback_high) / payback_high,
                f"Payback period of {payback:.1f} months exceeds the {payback_high:.0f}-month target. "
                "Raise average order value or reduce the initial investment.",
            )
        )

    safety = float(results.get("safety_margin", 0.0))
    safety_low, _ = INDUSTRY_BENCHMARKS["safety_margin"]
    if safety < safety_low:
        issues.append(
            (
                safety_low - safety,
                f"Margin of safety is {safety:.1%}, below the {safety_low:.0%} benchmark. Traffic and "
                "conversion gains are needed to absorb demand shortfalls.",
            )
        )

    issues.sort(key=lambda item: item[0], reverse=True)
    selected = [text for _, text in issues[:SUGGESTION_LIMIT]]

    top_driver = ranking[0][0] if ranking else None
    if not selected:
        if top_driver:
            selected.append(
                f"Operating indicators are within industry benchmarks. Keep monitoring {top_driver}, "
                "the most sensitive profit driver."
            )
        else:
            selected.append("Operating indicators are within industry benchmarks.")
    elif top_driver and len(selected) < SUGGESTION_LIMIT:
        selected.append(f"Monitor {top_driver} closely; it is the most sensitive profit driver.")
    return selected


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by monthly net profit swing for a +/-10% change, and suggest improvements."""
    swings: list[tuple[str, float]] = []
    for label, attr in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attr))
        low_project = replace(project, **{attr: base_value * (1.0 - SENSITIVITY_DELTA)})
        high_project = replace(project, **{attr: base_value * (1.0 + SENSITIVITY_DELTA)})
        swing = abs(_net_profit_for(high_project) - _net_profit_for(low_project))
        swings.append((label, float(swing)))
    swings.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(analysis_results, swings)
    return {"suggestions": suggestions, "sensitivity_analysis": swings}


def run_full_analysis(project: Project) -> dict[str, Any]:
    """Run prediction, cost analysis and sensitivity analysis in one call."""
    prediction = predict_daily_orders(project)
    results = analyze_costs_and_profits(project, prediction)
    results.update(perform_sensitivity_analysis(project, results))
    return results
