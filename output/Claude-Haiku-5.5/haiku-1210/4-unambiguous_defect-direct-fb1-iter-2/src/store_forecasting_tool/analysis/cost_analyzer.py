"""Cost structure, profit, payback, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
BULK_ORDER_THRESHOLD = 150          # daily orders needed for ingredient bulk pricing
BULK_INGREDIENT_DISCOUNT = 0.05     # relative reduction of ingredient ratio
DELIVERY_SUBSIDY_THRESHOLD = 200    # daily orders needed for platform fee reduction
DELIVERY_FEE_DISCOUNT = 0.20        # relative reduction of platform fee ratio
SENSITIVITY_SHOCK = 0.10
MAX_SUGGESTIONS = 5

# (display name, multiplier key)
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("daily_orders", "orders"),
    ("unit_price", "price"),
    ("ingredient_cost", "ingredient"),
    ("packaging_cost", "packaging"),
    ("commission", "commission"),
    ("platform_fee", "platform_fee"),
    ("rent", "rent"),
    ("labor_cost", "labor"),
    ("marketing_cost", "marketing"),
    ("initial_investment", "investment"),
)


def _financials(
    project: Project,
    daily_orders: float,
    unit_price: float,
    factors: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """Monthly financial model. ``factors`` are multipliers used for sensitivity analysis."""
    factors = factors or {}

    def mult(key: str) -> float:
        return float(factors.get(key, 1.0))

    orders = max(float(daily_orders) * mult("orders"), 0.0)
    price = max(float(unit_price) * mult("price"), 0.0)

    bulk_applied = orders >= BULK_ORDER_THRESHOLD
    ingredient_ratio = float(project.ingredient_cost_ratio) * mult("ingredient")
    if bulk_applied:
        ingredient_ratio *= 1.0 - BULK_INGREDIENT_DISCOUNT
    packaging_ratio = float(project.packaging_cost_ratio) * mult("packaging")
    commission_ratio = float(project.commission_rate) * mult("commission")
    delivery_applied = orders >= DELIVERY_SUBSIDY_THRESHOLD
    platform_ratio = float(project.platform_fee_rate) * mult("platform_fee")
    if delivery_applied:
        platform_ratio *= 1.0 - DELIVERY_FEE_DISCOUNT

    rent = float(project.monthly_rent) * mult("rent")
    labor = float(project.monthly_labor_cost) * mult("labor")
    marketing = float(project.monthly_marketing_cost) * mult("marketing")
    investment = float(project.initial_investment) * mult("investment")
    depreciation = investment / DEPRECIATION_MONTHS

    revenue = orders * DAYS_PER_MONTH * price
    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_ratio
    platform_cost = revenue * platform_ratio

    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost
    fixed_cost = rent + labor + marketing + depreciation
    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_cost - fixed_cost
    cash_flow = net_profit + depreciation

    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = investment / cash_flow
    else:
        payback = math.inf

    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio
    contribution = price * (1.0 - variable_ratio)
    if contribution > 0 and fixed_cost >= 0:
        break_even = fixed_cost / (DAYS_PER_MONTH * contribution)
    else:
        break_even = math.inf

    return {
        "daily_orders": orders,
        "unit_price": price,
        "revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_cost": platform_cost,
        "variable_cost": variable_cost,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_cost": fixed_cost,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
        "cash_flow": cash_flow,
        "payback": payback,
        "contribution_per_order": contribution,
        "break_even_daily_orders": break_even,
        "bulk_discount_applied": bool(bulk_applied),
        "delivery_subsidy_applied": bool(delivery_applied),
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict) -> Dict:
    """Cost structure, gross margin, net profit, payback and break-even analysis."""
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("adjusted_item_price", project.avg_item_price))
    fin = _financials(project, orders, price)
    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": fin["gross_margin"],
        "net_profit": fin["net_profit"],
        "payback_period_months": fin["payback"],
        "monthly_revenue": fin["revenue"],
        "monthly_gross_profit": fin["gross_profit"],
        "monthly_variable_cost": fin["variable_cost"],
        "monthly_fixed_cost": fin["fixed_cost"],
        "monthly_depreciation": fin["depreciation"],
        "monthly_cash_flow": fin["cash_flow"],
        "contribution_per_order": fin["contribution_per_order"],
        "break_even_daily_orders": fin["break_even_daily_orders"],
        "fixed_cost_breakdown": {
            "rent": fin["rent"],
            "labor": fin["labor"],
            "marketing": fin["marketing"],
            "depreciation": fin["depreciation"],
        },
        "variable_cost_breakdown": {
            "ingredient": fin["ingredient_cost"],
            "packaging": fin["packaging_cost"],
            "commission": fin["commission_cost"],
            "platform_fee": fin["platform_cost"],
        },
        "bulk_discount_applied": fin["bulk_discount_applied"],
        "delivery_subsidy_applied": fin["delivery_subsidy_applied"],
    }


def _build_suggestions(project: Project, fin: Dict[str, float], ranking: List[Tuple[str, float]]) -> List[str]:
    revenue = fin["revenue"]
    if revenue <= 0:
        return [
            "Forecast revenue is zero: check daily customers, conversion rate and item price "
            "before making any decision."
        ]

    issues: List[str] = []
    if fin["net_profit"] < 0:
        issues.append(
            f"Monthly net profit is negative ({fin['net_profit']:,.0f} CNY): reduce fixed costs "
            "or raise daily order volume."
        )
    payback = fin["payback"]
    if not math.isfinite(payback):
        issues.append(
            "The store does not pay back its initial investment under current assumptions; "
            "revisit the investment scale and the volume plan."
        )
    elif payback > 24:
        issues.append(
            f"Payback period of {payback:.1f} months exceeds the 24-month target; "
            "lower the initial investment or improve volume."
        )
    rent_ratio = fin["rent"] / revenue
    if rent_ratio > 0.15:
        issues.append(
            f"Rent takes {rent_ratio:.1%} of revenue (benchmark <= 15%): renegotiate the lease "
            "or choose a site with higher traffic."
        )
    labor_ratio = fin["labor"] / revenue
    if labor_ratio > 0.30:
        issues.append(
            f"Labor cost takes {labor_ratio:.1%} of revenue (benchmark <= 30%): optimise shift "
            "scheduling and core staffing."
        )
    delivery_ratio = float(project.commission_rate) + float(project.platform_fee_rate)
    if delivery_ratio > 0.25:
        issues.append(
            f"Delivery commission and platform fees total {delivery_ratio:.1%} of sales: "
            "negotiate rates or shift orders to direct channels."
        )
    if fin["gross_margin"] < 0.55:
        issues.append(
            f"Gross profit margin is {fin['gross_margin']:.1%} (benchmark >= 55%): review menu "
            "pricing and ingredient procurement."
        )
    be = fin["break_even_daily_orders"]
    if math.isfinite(be) and fin["daily_orders"] < be * 1.2:
        issues.append(
            f"Safety margin over break-even is below 20% (break-even {be:.1f} orders/day): "
            "build a traffic-driving plan before opening."
        )
    if not fin["bulk_discount_applied"]:
        issues.append(
            f"Daily orders are below the bulk-purchase threshold ({BULK_ORDER_THRESHOLD}); "
            "reaching it unlocks an ingredient discount."
        )

    result: List[str] = []
    if issues:
        result.extend(issues[:3])
    else:
        result.append("Key indicators are within benchmark ranges; keep monitoring them monthly.")
    for name, swing in ranking[:2]:
        result.append(
            f"Most sensitive driver '{name}': a 10% change moves monthly net profit by "
            f"{swing:,.0f} CNY; prioritise controlling it."
        )
    return result[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict) -> Dict:
    """One-at-a-time sensitivity of monthly net profit to +/-10% changes in each driver."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = _financials(project, orders, price)

    ranking: List[Tuple[str, float]] = []
    for display_name, key in SENSITIVITY_FACTORS:
        up = _financials(project, orders, price, {key: 1.0 + SENSITIVITY_SHOCK})["net_profit"]
        down = _financials(project, orders, price, {key: 1.0 - SENSITIVITY_SHOCK})["net_profit"]
        ranking.append((display_name, round(abs(up - down), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, base, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
