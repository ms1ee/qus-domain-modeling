"""Cost structure, break-even, profitability and sensitivity analysis."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import PARAMETER_ORDER, Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_SHIFT = 0.10
MAX_BREAK_EVEN_DAILY_ORDERS = 1e7


def tier_discount(project: Project, daily_orders: float) -> float:
    """Ingredient discount earned by reaching a monthly order tier."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    discount = 0.0
    for threshold, rate in project.cost_tiers:
        if monthly_orders >= threshold:
            discount = max(discount, float(rate))
    return discount


def variable_cost_ratio(project: Project) -> float:
    """Variable cost as a share of revenue (before tier discounts)."""
    return (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )


def monthly_cost_breakdown(project: Project, daily_orders: float, unit_price: float) -> Dict[str, float]:
    """Monthly revenue, variable and fixed costs, and profit at a given volume."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price
    discount = tier_discount(project, daily_orders)

    ingredient = revenue * project.ingredient_cost_ratio * (1.0 - discount)
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform_fee = revenue * project.platform_fee_rate
    variable = ingredient + packaging + commission + platform_fee

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )
    gross_profit = revenue - ingredient - packaging
    total_cost = variable + fixed
    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform_fee,
        "variable_cost": variable,
        "rent": project.monthly_rent,
        "labor_cost": project.monthly_labor_cost,
        "marketing_cost": project.monthly_marketing_cost,
        "depreciation": depreciation,
        "fixed_cost": fixed,
        "total_cost": total_cost,
        "gross_profit": gross_profit,
        "net_profit": revenue - total_cost,
        "ingredient_discount": discount,
    }


def find_break_even_daily_orders(project: Project, unit_price: float) -> float:
    """Smallest average daily order volume with non-negative monthly net profit.

    Returns ``math.inf`` when break-even cannot be reached (non-positive contribution).
    """

    def profit(volume: float) -> float:
        return monthly_cost_breakdown(project, volume, unit_price)["net_profit"]

    if profit(0.0) >= 0:
        return 0.0
    high = 1.0
    while profit(high) < 0:
        high *= 2.0
        if high > MAX_BREAK_EVEN_DAILY_ORDERS:
            return math.inf
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if profit(mid) < 0:
            low = mid
        else:
            high = mid
    return high


def contribution_by_category(project: Project, unit_price: float, daily_orders: float) -> Dict[str, Dict[str, float]]:
    """Unit contribution and daily contribution attributed to each category."""
    margin_ratio = 1.0 - variable_cost_ratio(project)
    unit_contribution = unit_price * margin_ratio
    result: Dict[str, Dict[str, float]] = {}
    for name, share in project.categories.items():
        result[name] = {
            "share": share,
            "unit_contribution": unit_contribution,
            "contribution_margin_ratio": margin_ratio,
            "daily_contribution": daily_orders * share * unit_contribution,
        }
    return result


def _payback_months(investment: float, monthly_cash_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_cash_profit <= 0:
        return math.inf
    return investment / monthly_cash_profit


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, profitability, payback and break-even figures."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results["customer_unit_price"])
    breakdown = monthly_cost_breakdown(project, daily_orders, unit_price)

    revenue = breakdown["revenue"]
    gross_margin = breakdown["gross_profit"] / revenue if revenue > 0 else 0.0
    ratio = variable_cost_ratio(project)
    contribution_per_order = unit_price * (1.0 - ratio)

    break_even_daily = find_break_even_daily_orders(project, unit_price)
    if math.isinf(break_even_daily):
        break_even_revenue = math.inf
    else:
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * unit_price

    cash_profit = breakdown["net_profit"] + breakdown["depreciation"]
    payback = _payback_months(project.initial_investment, cash_profit)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "list_price": project.avg_item_price,
        "platform_subsidy_rate": project.platform_subsidy_rate,
        "gross_profit_margin": gross_margin,
        "net_profit": breakdown["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": breakdown["gross_profit"],
        "monthly_variable_costs": breakdown["variable_cost"],
        "fixed_costs_monthly": breakdown["fixed_cost"],
        "monthly_cash_profit": cash_profit,
        "initial_investment": project.initial_investment,
        "variable_cost_ratio": ratio,
        "variable_cost_per_order": unit_price * ratio,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "contribution_by_category": contribution_by_category(project, unit_price, daily_orders),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))

    if revenue <= 0:
        suggestions.append(
            "Revenue is zero under the current inputs: review traffic, exposure and "
            "conversion assumptions before committing investment."
        )
        rent_ratio = labor_ratio = marketing_ratio = 0.0
    else:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue

    ingredient_bench = BENCHMARKS["ingredient_cost_ratio"]
    if project.ingredient_cost_ratio > float(ingredient_bench["max"]):
        suggestions.append(
            f"Ingredient cost ratio {_pct(project.ingredient_cost_ratio)} exceeds the "
            f"{_pct(float(ingredient_bench['max']))} benchmark: renegotiate supplier contracts, "
            "tighten portion control and use bulk-purchase discount tiers."
        )

    rent_bench = BENCHMARKS["rent_to_revenue_ratio"]
    if revenue > 0 and rent_ratio > float(rent_bench["max"]):
        suggestions.append(
            f"Rent takes {_pct(rent_ratio)} of revenue (benchmark at most "
            f"{_pct(float(rent_bench['max']))}): renegotiate the lease or grow revenue in "
            "high-traffic dayparts."
        )

    labor_bench = BENCHMARKS["labor_to_revenue_ratio"]
    if revenue > 0 and labor_ratio > float(labor_bench["max"]):
        suggestions.append(
            f"Labour cost is {_pct(labor_ratio)} of revenue: align shift scheduling with the "
            "weekday, weekend and holiday demand curve."
        )

    channel_limit = float(BENCHMARKS["commission_rate"]["max"]) + float(BENCHMARKS["platform_fee_rate"]["max"])
    channel_ratio = project.commission_rate + project.platform_fee_rate
    if channel_ratio > channel_limit:
        suggestions.append(
            f"Platform commission and fees total {_pct(channel_ratio)} of revenue: promote "
            "private-domain ordering to reduce reliance on delivery channels."
        )

    conv_bench = BENCHMARKS["conversion_rate"]
    if project.conversion_rate < float(conv_bench["min"]):
        suggestions.append(
            f"In-store conversion rate {_pct(project.conversion_rate)} is below the "
            f"{_pct(float(conv_bench['min']))} floor: improve menu presentation and category matching."
        )

    subsidy_bench = BENCHMARKS["platform_subsidy_rate"]
    if project.platform_subsidy_rate > float(subsidy_bench["max"]):
        suggestions.append(
            f"Platform subsidy of {_pct(project.platform_subsidy_rate)} is above benchmark: "
            "limit subsidy campaigns to peak periods to protect unit price."
        )

    if float(results.get("net_profit", 0.0)) < 0:
        suggestions.append(
            f"Monthly net profit is negative: forecast {float(results['predicted_daily_orders']):.1f} "
            f"orders/day against a break-even of {float(results['break_even_daily_orders']):.1f} orders/day."
        )

    if ranking:
        top_name, top_impact = ranking[0]
        suggestions.append(
            f"The most sensitive factor is '{top_name}' (impact {_pct(top_impact)}): place it "
            "under weekly monitoring."
        )

    generic = [
        "Introduce peak-hour staffing plans aligned with the weekday, weekend and holiday demand curve.",
        "Track daily order volume against the break-even threshold every week.",
        "Review the category mix quarterly and promote the highest-contribution categories.",
        "Test subsidy campaigns in small windows to measure price elasticity before scaling.",
    ]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by impact on net profit and generate improvement suggestions.

    Each parameter is moved +/-10% and the swing in monthly net profit is
    normalised by the base net profit magnitude.
    """
    base_profit = float(analysis_results["net_profit"])
    scale = max(abs(base_profit), 1.0)

    ranking: List[Tuple[str, float]] = []
    for parameter in PARAMETER_ORDER:
        original = float(getattr(project, parameter))
        upper = project.clone()
        setattr(upper, parameter, original * (1.0 + SENSITIVITY_SHIFT))
        lower = project.clone()
        setattr(lower, parameter, original * (1.0 - SENSITIVITY_SHIFT))
        swing = abs(_net_profit_for(upper) - _net_profit_for(lower))
        ranking.append((parameter, float(swing / scale)))

    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
