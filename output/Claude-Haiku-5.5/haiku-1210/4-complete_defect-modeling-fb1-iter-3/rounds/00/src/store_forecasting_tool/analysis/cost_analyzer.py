"""Cost structure analysis, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Optional

from .prediction_engine import predict_daily_orders

OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5
PAYBACK_BENCHMARK_MONTHS = 36.0
GROSS_PROFIT_MARGIN_BENCHMARK = 0.60
RENT_RATIO_BENCHMARK = 0.15
LABOR_RATIO_BENCHMARK = 0.30
SENSITIVITY_STEP = 0.10

SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "In-store conversion rate"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity_coefficient", "Price elasticity coefficient"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("category_influence_factor", "Category influence factor"),
)


def _tier_value(tiers: Any, orders: float) -> float:
    """Value of the highest tier whose threshold is reached by ``orders`` (0 if none)."""
    best = 0.0
    for tier in sorted(tiers or [], key=lambda item: float(item[0])):
        threshold, value = float(tier[0]), float(tier[1])
        if orders >= threshold:
            best = value
    return best


def _payback(investment: float, monthly_cash_flow: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_cash_flow <= 0:
        return float("inf")
    return investment / monthly_cash_flow


def _category_contributions(
    categories: dict[str, float], monthly_orders: float, unit_contribution: float
) -> dict[str, dict[str, float]]:
    total = sum(max(0.0, float(v)) for v in categories.values())
    if total <= 0:
        return {}
    result: dict[str, dict[str, float]] = {}
    for name, ratio in categories.items():
        share = max(0.0, float(ratio)) / total
        result[name] = {
            "share": round(share, 4),
            "unit_contribution": round(unit_contribution, 2),
            "monthly_contribution": round(monthly_orders * share * unit_contribution, 2),
        }
    return result


def analyze_costs_and_profits(project: Any, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Analyse monthly costs, profit, payback and break-even for a project.

    Every returned value is a number (never None). A store that never pays back
    reports ``payback_period_months`` as infinity.
    """
    orders = max(0.0, float(prediction_results.get("predicted_daily_orders", 0.0)))
    price = float(prediction_results.get("adjusted_avg_item_price", project.avg_item_price))
    days = OPERATING_DAYS_PER_MONTH

    discount = _tier_value(project.ingredient_discount_tiers, orders)
    subsidy_per_order = _tier_value(project.delivery_subsidy_tiers, orders)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    monthly_orders = orders * days
    sales = monthly_orders * price
    delivery_income = monthly_orders * subsidy_per_order
    monthly_revenue = sales + delivery_income

    ingredient_cost = sales * ingredient_ratio
    packaging_cost = sales * packaging_ratio
    commission_cost = sales * commission_ratio
    platform_fee = sales * platform_ratio
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_fee

    investment = float(project.initial_investment)
    depreciation = investment / (DEPRECIATION_YEARS * 12)
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_cost = rent + labor + marketing + depreciation

    net_profit = monthly_revenue - variable_cost - fixed_cost
    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    monthly_cash_flow = net_profit + depreciation
    payback = _payback(investment, monthly_cash_flow)

    variable_per_order = price * variable_ratio
    unit_contribution = price - variable_per_order + subsidy_per_order
    unit_base_price = price + subsidy_per_order
    contribution_ratio = unit_contribution / unit_base_price if unit_base_price > 0 else 0.0
    if unit_contribution > 0:
        break_even_orders = fixed_cost / (days * unit_contribution)
        break_even_revenue = break_even_orders * days * unit_base_price
    else:
        break_even_orders = float("inf")
        break_even_revenue = float("inf")

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(gross_margin, 4),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_variable_cost": round(variable_cost, 2),
        "monthly_fixed_cost": round(fixed_cost, 2),
        "monthly_depreciation": round(depreciation, 2),
        "monthly_ingredient_cost": round(ingredient_cost, 2),
        "monthly_packaging_cost": round(packaging_cost, 2),
        "monthly_commission_cost": round(commission_cost, 2),
        "monthly_platform_fee": round(platform_fee, 2),
        "monthly_delivery_subsidy": round(delivery_income, 2),
        "monthly_cash_flow": round(monthly_cash_flow, 2),
        "ingredient_discount_rate": round(discount, 4),
        "variable_cost_per_order": round(variable_per_order, 2),
        "delivery_subsidy_per_order": round(subsidy_per_order, 2),
        "unit_contribution": round(unit_contribution, 2),
        "contribution_margin_ratio": round(contribution_ratio, 4),
        "break_even_daily_orders": round(break_even_orders, 2),
        "break_even_monthly_revenue": round(break_even_revenue, 2),
        "initial_investment": round(investment, 2),
        "cost_structure": {
            "fixed": {
                "monthly_rent": round(rent, 2),
                "monthly_labor_cost": round(labor, 2),
                "monthly_marketing_cost": round(marketing, 2),
                "equipment_depreciation": round(depreciation, 2),
            },
            "variable": {
                "ingredients": round(ingredient_cost, 2),
                "packaging": round(packaging_cost, 2),
                "commission": round(commission_cost, 2),
                "platform_fee": round(platform_fee, 2),
            },
        },
        "category_contributions": _category_contributions(
            project.categories, monthly_orders, unit_contribution
        ),
    }


def _next_tier_threshold(tiers: Any, orders: float) -> Optional[float]:
    thresholds = [float(t[0]) for t in (tiers or []) if float(t[0]) > orders]
    return min(thresholds) if thresholds else None


def _build_suggestions(
    project: Any, results: dict[str, Any], ranking: list[tuple[str, float]]
) -> list[str]:
    suggestions: list[str] = []
    orders = results["predicted_daily_orders"]
    net = results["net_profit"]
    gross_margin = results["gross_profit_margin"]
    payback = results["payback_period_months"]
    break_even = results["break_even_daily_orders"]
    revenue = results["monthly_revenue"]

    if net < 0:
        suggestions.append(
            f"The store is loss-making at {orders:.1f} orders/day (monthly net profit "
            f"{net:,.0f}). Raise traffic or conversion, or reduce fixed costs before investing."
        )
    if gross_margin < GROSS_PROFIT_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin of {gross_margin * 100:.1f}% is below the "
            f"{GROSS_PROFIT_MARGIN_BENCHMARK * 100:.0f}% benchmark; review ingredient "
            "and packaging costs or pricing."
        )
    if not math.isfinite(payback):
        suggestions.append(
            "Cash flow is not positive, so the initial investment never pays back under "
            "current assumptions."
        )
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback of {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month "
            "benchmark; consider lowering the initial investment or improving margins."
        )
    if math.isfinite(break_even) and break_even > orders:
        suggestions.append(
            f"Break-even requires {break_even:.1f} orders/day versus a forecast of "
            f"{orders:.1f}; the store needs more volume to cover its costs."
        )
    if results.get("ingredient_discount_rate", 0.0) == 0.0:
        next_threshold = _next_tier_threshold(project.ingredient_discount_tiers, orders)
        if next_threshold is not None:
            suggestions.append(
                f"Reaching {next_threshold:.0f} orders/day unlocks a bulk ingredient discount."
            )
    if revenue > 0:
        rent_ratio = float(project.monthly_rent) / revenue
        labor_ratio = float(project.monthly_labor_cost) / revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            suggestions.append(
                f"Rent equals {rent_ratio * 100:.1f}% of revenue (benchmark "
                f"{RENT_RATIO_BENCHMARK * 100:.0f}%); negotiate rent or relocate."
            )
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            suggestions.append(
                f"Labor cost equals {labor_ratio * 100:.1f}% of revenue (benchmark "
                f"{LABOR_RATIO_BENCHMARK * 100:.0f}%); optimise staffing schedules."
            )
    if ranking:
        top_name, top_score = ranking[0]
        suggestions.append(
            f"Net profit is most sensitive to {top_name} ({top_score:+.2f}% change in net "
            "profit for a +10% change); monitor and control this factor first."
        )
    if not suggestions:
        suggestions.append(
            "All key indicators are within benchmark ranges; the store is feasible under "
            "current assumptions."
        )
    return suggestions


def perform_sensitivity_analysis(project: Any, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank factors by their effect on monthly net profit.

    Each factor is increased by 10% (on a copy of the project), the forecast and
    cost analysis are re-run, and the percentage change in net profit relative to
    ``analysis_results["net_profit"]`` is recorded. Returns ``"sensitivity_analysis"``
    as a list of (factor name, percent change) pairs sorted by absolute impact,
    and ``"suggestions"`` as a list of strings.
    """
    base_profit = float(analysis_results["net_profit"])
    denominator = max(abs(base_profit), 1.0)
    scores: list[tuple[str, float]] = []

    for attribute, label in SENSITIVITY_FACTORS:
        original = getattr(project, attribute, None)
        if original is None:
            continue
        variant = copy.copy(project)
        setattr(variant, attribute, float(original) * (1.0 + SENSITIVITY_STEP))
        forecast = predict_daily_orders(variant)
        variant_results = analyze_costs_and_profits(variant, forecast)
        change = (variant_results["net_profit"] - base_profit) / denominator * 100.0
        scores.append((label, round(change, 2)))

    scores.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, scores)
    return {"suggestions": suggestions, "sensitivity_analysis": scores}
