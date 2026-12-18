"""Cost structure, profitability, break-even and sensitivity analysis."""
from __future__ import annotations

import dataclasses
from typing import Any

from ..core.constants import BENCHMARKS, CATEGORY_COST_INTENSITY

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0          # reported when the store never pays back
BREAK_EVEN_UNREACHABLE = 9_999_999.0
SENSITIVITY_STEP = 0.10

# (monthly order threshold, discount on ingredient cost ratio) - bulk purchasing tiers.
INGREDIENT_BULK_TIERS = ((0, 0.00), (3000, 0.02), (6000, 0.04))
# (monthly order threshold, platform fee rebate) - delivery platform threshold subsidies.
PLATFORM_FEE_TIERS = ((0, 0.00), (4500, 0.01))

_SENSITIVITY_FIELDS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)


def _tier_value(tiers: tuple, monthly_orders: float) -> float:
    value = tiers[0][1]
    for threshold, tier_value in tiers:
        if monthly_orders >= threshold:
            value = tier_value
    return value


def _effective_rates(project: Any, monthly_orders: float) -> tuple[float, float]:
    discount = _tier_value(INGREDIENT_BULK_TIERS, monthly_orders)
    rebate = _tier_value(PLATFORM_FEE_TIERS, monthly_orders)
    ingredient = float(project.ingredient_cost_ratio) * (1.0 - discount)
    platform = max(0.0, float(project.platform_fee_rate) - rebate)
    return ingredient, platform


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _financials(project: Any, daily_orders: float, unit_price: float) -> dict[str, float]:
    """Monthly financial model shared by the analysis and sensitivity routines."""
    daily_orders = max(0.0, float(daily_orders))
    unit_price = float(unit_price)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    ingredient_ratio, platform_fee = _effective_rates(project, monthly_orders)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_rate = float(project.commission_rate)

    revenue = monthly_orders * unit_price
    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_fee
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_cost

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_cost = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    net_profit = revenue - variable_cost - fixed_cost

    variable_ratio = ingredient_ratio + packaging_ratio + commission_rate + platform_fee
    contribution_per_order = unit_price * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        break_even_daily = fixed_cost / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = BREAK_EVEN_UNREACHABLE

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_cost": platform_cost,
        "monthly_variable_costs": variable_cost,
        "depreciation": depreciation,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "monthly_fixed_costs": fixed_cost,
        "monthly_gross_profit": gross_profit,
        "net_profit": net_profit,
        "gross_profit_margin": _ratio(gross_profit, revenue) * 100.0,
        "food_cost_ratio": _ratio(ingredient_cost + packaging_cost, revenue),
        "labor_cost_ratio": _ratio(labor, revenue),
        "rent_cost_ratio": _ratio(rent, revenue),
        "ingredient_ratio_effective": ingredient_ratio,
        "packaging_ratio": packaging_ratio,
        "platform_fee_effective": platform_fee,
        "variable_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_daily,
    }


def _payback(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return PAYBACK_CAP_MONTHS
    return min(PAYBACK_CAP_MONTHS, investment / net_profit)


def _category_intensity(name: str) -> float:
    lowered = str(name).lower()
    for keyword, value in CATEGORY_COST_INTENSITY.items():
        if keyword in lowered:
            return value
    return 1.0


def _category_contributions(project: Any, unit_price: float, fin: dict) -> dict[str, float]:
    other = fin["packaging_ratio"] + float(project.commission_rate) + fin["platform_fee_effective"]
    result: dict[str, float] = {}
    for name in project.categories:
        ingredient = fin["ingredient_ratio_effective"] * _category_intensity(name)
        result[name] = round(unit_price * (1.0 - ingredient - other), 4)
    return result


def analyze_costs_and_profits(project: Any, prediction_results: dict) -> dict:
    """Compute unit economics, profitability KPIs and break-even figures."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results.get("effective_unit_price", project.avg_item_price))
    fin = _financials(project, daily_orders, unit_price)
    payback = _payback(float(project.initial_investment), fin["net_profit"])

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "menu_price": float(project.avg_item_price),
        "gross_profit_margin": round(fin["gross_profit_margin"], 4),
        "net_profit": fin["net_profit"],
        "payback_period_months": payback,
        "monthly_orders": fin["monthly_orders"],
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_fixed_costs": fin["monthly_fixed_costs"],
        "monthly_variable_costs": fin["monthly_variable_costs"],
        "monthly_gross_profit": fin["monthly_gross_profit"],
        "contribution_per_order": fin["contribution_per_order"],
        "break_even_daily_orders": fin["break_even_daily_orders"],
        "food_cost_ratio": fin["food_cost_ratio"],
        "labor_cost_ratio": fin["labor_cost_ratio"],
        "rent_cost_ratio": fin["rent_cost_ratio"],
        "fixed_cost_breakdown": {
            "rent": fin["rent"],
            "labor": fin["labor"],
            "marketing": fin["marketing"],
            "equipment_depreciation": fin["depreciation"],
        },
        "variable_cost_breakdown": {
            "ingredients": fin["ingredient_cost"],
            "packaging": fin["packaging_cost"],
            "commission": fin["commission_cost"],
            "platform_fee": fin["platform_cost"],
        },
        "unit_contribution_by_category": _category_contributions(project, unit_price, fin),
    }


def _impact_pct(base: float, scenario: float) -> float:
    return (scenario - base) / max(abs(base), 1.0) * 100.0


def perform_sensitivity_analysis(project: Any, analysis_results: dict) -> dict:
    """Rank factors by the effect of a +10% change on monthly net profit."""
    daily_orders = float(analysis_results["predicted_daily_orders"])
    unit_price = float(analysis_results["avg_item_price"])
    base_fin = _financials(project, daily_orders, unit_price)
    base = base_fin["net_profit"]
    step = 1.0 + SENSITIVITY_STEP

    impacts: list[tuple[str, float]] = [
        ("daily_orders", _impact_pct(base, _financials(project, daily_orders * step, unit_price)["net_profit"])),
        ("avg_item_price", _impact_pct(base, _financials(project, daily_orders, unit_price * step)["net_profit"])),
    ]
    for field in _SENSITIVITY_FIELDS:
        current = float(getattr(project, field))
        if current == 0:
            impacts.append((field, 0.0))
            continue
        changed = dataclasses.replace(project, **{field: current * step})
        scenario = _financials(changed, daily_orders, unit_price)["net_profit"]
        impacts.append((field, _impact_pct(base, scenario)))

    ranking = sorted(
        [(name, round(value, 4)) for name, value in impacts],
        key=lambda item: abs(item[1]),
        reverse=True,
    )
    suggestions = _build_suggestions(project, analysis_results, base_fin, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(
    project: Any,
    analysis_results: dict,
    fin: dict,
    ranking: list[tuple[str, float]],
) -> list[str]:
    suggestions: list[str] = []
    revenue = fin["monthly_revenue"]
    net = fin["net_profit"]
    payback = float(analysis_results.get("payback_period_months", PAYBACK_CAP_MONTHS))
    orders = float(analysis_results["predicted_daily_orders"])
    break_even = fin["break_even_daily_orders"]

    if revenue <= 0:
        suggestions.append(
            "No revenue is forecast. Check daily customers, conversion rate and average item price."
        )
    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f}). Raise order volume or reduce fixed costs "
            "(rent, labor, marketing) before opening."
        )
    if payback >= PAYBACK_CAP_MONTHS:
        suggestions.append("The initial investment is not recovered under current assumptions.")
    elif payback > BENCHMARKS["payback_months"]:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {BENCHMARKS['payback_months']:.0f}-month "
            "benchmark. Consider reducing the initial investment or improving margins."
        )
    if fin["food_cost_ratio"] > BENCHMARKS["food_cost_ratio"]:
        suggestions.append(
            f"Food cost ratio {fin['food_cost_ratio']:.0%} is above the {BENCHMARKS['food_cost_ratio']:.0%} "
            "benchmark. Negotiate bulk purchasing and review menu pricing."
        )
    if fin["labor_cost_ratio"] > BENCHMARKS["labor_cost_ratio"]:
        suggestions.append(
            f"Labor cost ratio {fin['labor_cost_ratio']:.0%} is above the {BENCHMARKS['labor_cost_ratio']:.0%} "
            "benchmark. Optimize staffing schedules to match demand peaks."
        )
    if fin["rent_cost_ratio"] > BENCHMARKS["rent_cost_ratio"]:
        suggestions.append(
            f"Rent ratio {fin['rent_cost_ratio']:.0%} is above the {BENCHMARKS['rent_cost_ratio']:.0%} "
            "benchmark. Renegotiate the lease or consider a lower-cost location."
        )
    if fin["gross_profit_margin"] / 100.0 < BENCHMARKS["gross_margin"]:
        suggestions.append(
            f"Gross profit margin {fin['gross_profit_margin']:.1f}% is below the "
            f"{BENCHMARKS['gross_margin'] * 100:.0f}% benchmark. Review ingredient cost and pricing."
        )
    if fin["platform_fee_effective"] + float(project.commission_rate) > 0.25:
        suggestions.append(
            "Platform commission and fees exceed 25% of revenue. Shift part of the volume to "
            "direct channels or negotiate platform rates."
        )
    if break_even < BREAK_EVEN_UNREACHABLE and orders < break_even:
        gap = (break_even - orders) / max(break_even, 1e-9) * 100.0
        suggestions.append(
            f"Forecast volume {orders:.1f} orders/day is below break-even {break_even:.1f}; "
            f"about {gap:.0f}% more orders are needed."
        )
    elif break_even < BREAK_EVEN_UNREACHABLE and orders > 0:
        margin = (orders - break_even) / orders * 100.0
        suggestions.append(f"Safety margin above break-even is {margin:.0f}% of forecast volume.")
    if ranking:
        top_name, top_value = ranking[0]
        suggestions.append(
            f"Most sensitive driver: {top_name} ({top_value:+.2f}% net profit for a +10% change). "
            "Focus management attention here."
        )
    if not suggestions:
        suggestions.append(
            "All key metrics are within industry benchmarks; proceed to detailed site validation."
        )
    return suggestions
