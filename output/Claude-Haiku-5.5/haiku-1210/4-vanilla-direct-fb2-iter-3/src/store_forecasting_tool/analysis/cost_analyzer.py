"""Cost structure, profit, break-even and sensitivity analysis."""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.reference_data import INDUSTRY_BENCHMARKS, PAYBACK_BENCHMARK_MONTHS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 99999.0
CVP_POINTS = 20
SENSITIVITY_STEP = 0.10
MIN_SUGGESTIONS = 3
MAX_SUGGESTIONS = 5
MAX_SUBSIDY_RATE = 0.95

# (minimum daily orders, discount applied to ingredient cost ratio)
INGREDIENT_DISCOUNT_TIERS = ((400.0, 0.06), (250.0, 0.03))
# (minimum daily orders, delivery subsidy rebate as ratio of revenue)
DELIVERY_REBATE_TIERS = ((300.0, 0.01), (200.0, 0.005))

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "platform_subsidy_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)

GENERIC_SUGGESTIONS = (
    "Introduce combo meals to raise the average item price without raising customer prices.",
    "Track in-store conversion weekly and tune menu displays and promotions accordingly.",
    "Schedule staffing around the weekday/weekend demand curve to control labour cost.",
)


def _tier_value(orders: float, tiers) -> float:
    for threshold, value in tiers:
        if orders >= threshold:
            return value
    return 0.0


def customer_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    subsidy = min(MAX_SUBSIDY_RATE, max(0.0, float(project.platform_subsidy_rate)))
    return float(project.avg_item_price) * (1.0 - subsidy)


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly economics, unit contribution, break-even and payback.

    All returned values are numeric (never None). Monetary values are in CNY per month
    unless the key says otherwise.
    """
    orders = max(0.0, float(prediction_results.get("predicted_daily_orders", 0.0)))
    price = max(0.0, float(prediction_results.get("customer_unit_price", customer_unit_price(project))))

    ingredient_discount = _tier_value(orders, INGREDIENT_DISCOUNT_TIERS)
    rebate_ratio = _tier_value(orders, DELIVERY_REBATE_TIERS)
    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio - rebate_ratio

    monthly_revenue = orders * price * DAYS_PER_MONTH
    variable_breakdown = {
        "ingredients": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
        "delivery_rebate": -monthly_revenue * rebate_ratio,
    }
    monthly_variable = sum(variable_breakdown.values())
    gross_profit = monthly_revenue - monthly_variable
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    rent = max(0.0, float(project.monthly_rent))
    labor = max(0.0, float(project.monthly_labor_cost))
    marketing = max(0.0, float(project.monthly_marketing_cost))
    depreciation = max(0.0, float(project.initial_investment)) / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
    }
    cash_fixed = rent + labor + marketing
    fixed_total = cash_fixed + depreciation

    cash_profit = gross_profit - cash_fixed
    net_profit = gross_profit - fixed_total

    unit_contribution = price * (1.0 - variable_ratio)
    if unit_contribution > 0:
        break_even_orders = min(BREAK_EVEN_CAP_ORDERS, fixed_total / (unit_contribution * DAYS_PER_MONTH))
    else:
        break_even_orders = BREAK_EVEN_CAP_ORDERS

    if project.initial_investment <= 0:
        payback = 0.0
    elif cash_profit > 0:
        payback = min(PAYBACK_CAP_MONTHS, float(project.initial_investment) / cash_profit)
    else:
        payback = PAYBACK_CAP_MONTHS

    # Cost-volume-profit curve over a range of daily order scenarios
    max_orders = min(BREAK_EVEN_CAP_ORDERS, max(orders * 2.0, break_even_orders * 1.5, 10.0))
    step = max_orders / CVP_POINTS
    order_points = [round(step * i, 2) for i in range(CVP_POINTS + 1)]
    revenue_curve = [round(n * price * DAYS_PER_MONTH, 2) for n in order_points]
    cost_curve = [
        round(fixed_total + n * price * DAYS_PER_MONTH * variable_ratio, 2) for n in order_points
    ]

    rent_ratio = rent / monthly_revenue if monthly_revenue > 0 else 0.0
    labor_ratio = labor / monthly_revenue if monthly_revenue > 0 else 0.0
    marketing_ratio = marketing / monthly_revenue if monthly_revenue > 0 else 0.0

    category_contribution = {
        str(name): round(unit_contribution * float(ratio), 2)
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": price,
        "gross_profit_margin": round(gross_margin, 4),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_variable_cost": round(monthly_variable, 2),
        "gross_profit": round(gross_profit, 2),
        "monthly_cash_profit": round(cash_profit, 2),
        "fixed_cost_monthly": round(fixed_total, 2),
        "variable_cost_ratio": round(variable_ratio, 4),
        "unit_contribution": round(unit_contribution, 2),
        "break_even_daily_orders": round(break_even_orders, 2),
        "ingredient_discount": ingredient_discount,
        "rebate_ratio": rebate_ratio,
        "rent_ratio": round(rent_ratio, 4),
        "labor_ratio": round(labor_ratio, 4),
        "marketing_ratio": round(marketing_ratio, 4),
        "variable_cost_breakdown": {k: round(v, 2) for k, v in variable_breakdown.items()},
        "fixed_cost_breakdown": {k: round(v, 2) for k, v in fixed_breakdown.items()},
        "category_unit_contribution": category_contribution,
        "cvp_curve": {
            "orders": order_points,
            "revenue": revenue_curve,
            "total_cost": cost_curve,
        },
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    _, rent_high = INDUSTRY_BENCHMARKS["rent_ratio"][0], INDUSTRY_BENCHMARKS["rent_ratio"][1]
    _, labor_high = INDUSTRY_BENCHMARKS["labor_ratio"][0], INDUSTRY_BENCHMARKS["labor_ratio"][1]
    _, marketing_high = INDUSTRY_BENCHMARKS["marketing_ratio"][0], INDUSTRY_BENCHMARKS["marketing_ratio"][1]
    _, commission_high = INDUSTRY_BENCHMARKS["commission_rate"][0], INDUSTRY_BENCHMARKS["commission_rate"][1]

    if results["net_profit"] <= 0:
        suggestions.append(
            "Net profit is negative under current assumptions: prioritise raising daily order "
            "volume and trimming fixed monthly costs before opening."
        )
    if results["rent_ratio"] > rent_high:
        suggestions.append(
            f"Rent takes {results['rent_ratio']:.1%} of revenue (benchmark "
            f"{rent_high:.0%} or less): negotiate a rent-free fit-out period, a turnover-based "
            "lease or a smaller unit."
        )
    if results["labor_ratio"] > labor_high:
        suggestions.append(
            f"Labour takes {results['labor_ratio']:.1%} of revenue (benchmark "
            f"{labor_high:.0%} or less): optimise shift scheduling and cross-train staff."
        )
    if results["marketing_ratio"] > marketing_high:
        suggestions.append(
            f"Marketing takes {results['marketing_ratio']:.1%} of revenue: shift spend toward "
            "private-domain members and repeat-purchase campaigns."
        )
    if results["ingredient_discount"] == 0 and results["predicted_daily_orders"] < 250:
        suggestions.append(
            "Consolidate supplier purchasing to reach the 3% ingredient discount tier "
            "(about 250 orders per day)."
        )
    commission_total = float(project.commission_rate) + float(project.platform_fee_rate)
    if commission_total > commission_high:
        suggestions.append(
            f"Commission and platform fees consume {commission_total:.1%} of revenue: grow "
            "self-ordering and private-domain channels to reduce platform dependence."
        )
    if results["payback_period_months"] > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback of {results['payback_period_months']:.1f} months exceeds "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f} months: consider phased investment or lower fit-out cost."
        )
    for factor, impact in ranking[:2]:
        suggestions.append(
            f"Monitor {factor.replace('_', ' ')} closely: a 10% change moves monthly net profit "
            f"by about {impact:.1f}%."
        )
    for generic in GENERIC_SUGGESTIONS:
        if len(suggestions) >= MIN_SUGGESTIONS:
            break
        suggestions.append(generic)
    return suggestions[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on net profit and generate optimisation suggestions.

    sensitivity_analysis: list of (factor name, impact %) sorted by impact descending,
    where impact % is the average absolute change in net profit (relative to the base
    net profit) caused by a +/-10% change in the factor.
    """
    base_net_profit = float(analysis_results.get("net_profit", 0.0))
    scale = max(abs(base_net_profit), 1.0)
    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        up = replace(project, **{factor: base_value * (1 + SENSITIVITY_STEP)})
        down = replace(project, **{factor: base_value * (1 - SENSITIVITY_STEP)})
        np_up = _net_profit_for(up)
        np_down = _net_profit_for(down)
        impact = abs(np_up - np_down) / 2.0 / scale * 100.0
        impacts.append((factor, round(impact, 4)))
    impacts.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
