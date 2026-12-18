"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Dict, List, Tuple

from ..core.benchmarks import get_benchmark, meets_benchmark
from ..core.cost_rules import applicable_discount, default_ingredient_tiers, default_platform_fee_tiers
from ..core.project_models import DEFAULT_PLATFORM_SUBSIDY_RATE
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.40
EQUIPMENT_LIFE_MONTHS = 60
SENSITIVITY_SHOCK = 0.10
INF = float("inf")

SENSITIVITY_FACTORS = (
    ("Average item price", "avg_item_price"),
    ("Daily customers (traffic)", "daily_customers"),
    ("Order conversion rate", "conversion_rate"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly core labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
)


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if abs(denominator) > 1e-12 else 0.0


def _rules(project, attr: str, factory):
    if hasattr(project, attr):
        return getattr(project, attr)
    return factory()


def analyze_costs_and_profits(project, prediction_results) -> Dict:
    """Analyse monthly costs, profit, payback and break-even for the forecast."""
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    subsidy = float(
        prediction_results.get(
            "platform_subsidy_rate", getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
    )
    price = float(prediction_results.get("customer_unit_price", project.avg_item_price * (1.0 - subsidy)))

    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    # Tiered cost structure.
    ingredient_discount = applicable_discount(revenue, _rules(project, "ingredient_tiers", default_ingredient_tiers))
    delivery_discount = applicable_discount(
        monthly_orders, _rules(project, "platform_fee_tiers", default_platform_fee_tiers)
    )
    effective_ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    effective_platform_ratio = project.platform_fee_rate * (1.0 - delivery_discount)

    # Variable costs (scale with revenue).
    variable_breakdown = {
        "ingredients": revenue * effective_ingredient_ratio,
        "packaging": revenue * project.packaging_cost_ratio,
        "commission": revenue * project.commission_rate,
        "platform_fees": revenue * effective_platform_ratio,
    }
    variable_total = sum(variable_breakdown.values())

    # Fixed costs (do not scale with orders).
    equipment_depreciation = project.initial_investment * EQUIPMENT_SHARE_OF_INVESTMENT / EQUIPMENT_LIFE_MONTHS
    fixed_breakdown = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": equipment_depreciation,
    }
    fixed_total = sum(fixed_breakdown.values())

    gross_profit = revenue - variable_breakdown["ingredients"] - variable_breakdown["packaging"]
    gross_margin = _safe_ratio(gross_profit, revenue)
    contribution = revenue - variable_total
    contribution_ratio = _safe_ratio(contribution, revenue)
    variable_ratio = _safe_ratio(variable_total, revenue)
    net_profit = contribution - fixed_total

    unit_contribution = price * contribution_ratio
    if unit_contribution > 0:
        break_even_daily = fixed_total / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_daily = INF
    if contribution_ratio > 0:
        break_even_revenue = fixed_total / contribution_ratio
    else:
        break_even_revenue = INF

    investment = project.initial_investment
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = INF

    cost_ratios = {
        "ingredient_cost_ratio": effective_ingredient_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "platform_fee_rate": effective_platform_ratio,
        "commission_rate": project.commission_rate,
        "rent_to_revenue": _safe_ratio(project.monthly_rent, revenue),
        "labor_to_revenue": _safe_ratio(project.monthly_labor_cost, revenue),
        "marketing_to_revenue": _safe_ratio(project.monthly_marketing_cost, revenue),
        "variable_cost_ratio": variable_ratio,
    }

    return {
        "predicted_daily_orders": float(daily_orders),
        "avg_item_price": float(price),
        "monthly_revenue": float(revenue),
        "gross_profit_margin": float(gross_margin),
        "net_profit": float(net_profit),
        "net_profit_margin": float(_safe_ratio(net_profit, revenue)),
        "payback_period_months": float(payback),
        "monthly_fixed_costs": float(fixed_total),
        "monthly_variable_costs": float(variable_total),
        "fixed_cost_breakdown": {k: float(v) for k, v in fixed_breakdown.items()},
        "variable_cost_breakdown": {k: float(v) for k, v in variable_breakdown.items()},
        "variable_cost_ratio": float(variable_ratio),
        "contribution_margin_ratio": float(contribution_ratio),
        "unit_contribution": float(unit_contribution),
        "break_even_daily_orders": float(break_even_daily),
        "break_even_revenue": float(break_even_revenue),
        "ingredient_discount": float(ingredient_discount),
        "delivery_discount": float(delivery_discount),
        "cost_ratios": {k: float(v) for k, v in cost_ratios.items()},
    }


def _net_profit(project) -> float:
    return float(analyze_costs_and_profits(project, predict_daily_orders(project))["net_profit"])


def _build_suggestions(project, results: Dict, ranking: List[Tuple[str, float]]) -> List[str]:
    ratios = results["cost_ratios"]
    candidates: List[str] = []

    if ranking and ranking[0][1] > 0:
        top_name, top_impact = ranking[0]
        candidates.append(
            f"Put '{top_name}' under tight control: a 10% change moves monthly net profit by about "
            f"{top_impact:,.0f}, the largest sensitivity among all drivers."
        )

    if meets_benchmark("gross_profit_margin", results["gross_profit_margin"]) is False:
        bench = get_benchmark("gross_profit_margin")
        candidates.append(
            f"Gross margin is {results['gross_profit_margin']:.1%} versus a benchmark of "
            f"{bench.benchmarkValue:.0%}; review menu pricing, portion control and ingredient specifications."
        )
    if meets_benchmark("ingredient_cost_ratio", ratios["ingredient_cost_ratio"]) is False:
        candidates.append(
            f"Ingredient cost is {ratios['ingredient_cost_ratio']:.1%} of revenue; negotiate supplier contracts "
            "and use bulk purchasing tiers (ingredient discounts apply above monthly revenue thresholds)."
        )
    if meets_benchmark("rent_to_revenue", ratios["rent_to_revenue"]) is False:
        candidates.append(
            f"Rent takes {ratios['rent_to_revenue']:.1%} of revenue; renegotiate the lease or raise sales "
            "density per square metre."
        )
    if meets_benchmark("labor_to_revenue", ratios["labor_to_revenue"]) is False:
        candidates.append(
            f"Core labor cost is {ratios['labor_to_revenue']:.1%} of revenue; adjust shift scheduling to demand "
            "peaks and cross-train staff to improve labor productivity."
        )
    if meets_benchmark("conversion_rate", project.conversion_rate) is False:
        candidates.append(
            f"Order conversion is {project.conversion_rate:.1%}; improve storefront visibility, digital menu "
            "design and targeted promotions to lift conversion."
        )
    if meets_benchmark("platform_fee_rate", ratios["platform_fee_rate"]) is False:
        candidates.append(
            f"Platform fees absorb {ratios['platform_fee_rate']:.1%} of revenue; shift part of the demand to "
            "self-pickup and private-domain ordering."
        )
    payback = results["payback_period_months"]
    if math.isinf(payback) or payback > get_benchmark("payback_months").benchmarkValue:
        candidates.append(
            "The payback period is longer than the industry benchmark; consider reducing initial investment "
            "or fixed costs, or raising order volume."
        )
    if results["net_profit"] < 0 and math.isfinite(results["break_even_daily_orders"]):
        candidates.append(
            f"The store is loss-making at the forecast volume; it must reach about "
            f"{results['break_even_daily_orders']:.1f} orders per day to break even."
        )

    fallbacks = [
        "Track order volume by weekday, weekend and holiday curves and schedule inventory and staffing accordingly.",
        "Test category mix changes with the category influence factor to find the best-selling assortment.",
        "Review marketing spend against order uplift every month and cut campaigns with weak return.",
    ]
    for text in fallbacks:
        if len(candidates) >= 3:
            break
        if text not in candidates:
            candidates.append(text)
    return candidates[:5]


def perform_sensitivity_analysis(project, analysis_results) -> Dict:
    """Rank drivers by impact on monthly net profit (+/-10% shocks) and build suggestions."""
    if "cost_ratios" not in analysis_results or "net_profit" not in analysis_results:
        analysis_results = analyze_costs_and_profits(project, predict_daily_orders(project))

    ranking: List[Tuple[str, float]] = []
    for label, attr in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attr))
        upper = copy.copy(project)
        setattr(upper, attr, base_value * (1.0 + SENSITIVITY_SHOCK))
        lower = copy.copy(project)
        setattr(lower, attr, base_value * (1.0 - SENSITIVITY_SHOCK))
        impact = abs(_net_profit(upper) - _net_profit(lower)) / 2.0
        ranking.append((label, float(impact)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
