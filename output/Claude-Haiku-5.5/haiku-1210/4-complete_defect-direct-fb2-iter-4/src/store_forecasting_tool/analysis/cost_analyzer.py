"""Cost structure, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import clamp, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
PAYBACK_NEVER = float("inf")
PAYBACK_BENCHMARK_MONTHS = 24.0
GROSS_MARGIN_BENCHMARK = 0.60
RENT_SHARE_BENCHMARK = 0.15
LABOR_SHARE_BENCHMARK = 0.30
SENSITIVITY_STEP = 0.10
SCENARIO_SCALES = (0.5, 0.75, 1.0, 1.25, 1.5)

# Tiered cost structure: (minimum daily orders, discount)
BULK_INGREDIENT_TIERS = ((500.0, 0.08), (300.0, 0.05))
DELIVERY_SUBSIDY_TIERS = ((400.0, 0.01),)  # commission reduction at high volume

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
    "platform_subsidy_rate",
    "price_elasticity",
)


def _tier_value(daily_orders: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, value in tiers:
        if daily_orders >= threshold:
            return value
    return 0.0


def variable_cost_ratios(project: Project, daily_orders: float) -> Dict[str, float]:
    """Variable cost ratios (share of revenue) after tiered discounts."""
    ingredient = project.ingredient_cost_ratio * (
        1.0 - _tier_value(daily_orders, BULK_INGREDIENT_TIERS)
    )
    commission = max(
        0.0, project.commission_rate - _tier_value(daily_orders, DELIVERY_SUBSIDY_TIERS)
    )
    return {
        "ingredient": ingredient,
        "packaging": project.packaging_cost_ratio,
        "commission": commission,
        "platform_fee": project.platform_fee_rate,
    }


def monthly_fixed_cost_breakdown(project: Project) -> Dict[str, float]:
    """Monthly fixed costs including equipment depreciation."""
    return {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }


def _scan_limit(daily_orders: float) -> int:
    return int(max(daily_orders * 3.0, 1000.0))


def _profit_components(
    project: Project, price: float, fixed_total: float, daily_orders: float
) -> Tuple[float, float]:
    """Return (monthly revenue, monthly total cost) at a given daily volume."""
    ratios = variable_cost_ratios(project, daily_orders)
    revenue = daily_orders * price * DAYS_PER_MONTH
    variable = revenue * sum(ratios.values())
    return revenue, fixed_total + variable


def _find_break_even(
    project: Project, price: float, fixed_total: float, max_orders: int
) -> float:
    if price <= 0:
        return PAYBACK_NEVER
    for orders in range(1, max_orders + 1):
        revenue, cost = _profit_components(project, price, fixed_total, float(orders))
        if revenue >= cost:
            return float(orders)
    return PAYBACK_NEVER


def analyze_costs_and_profits(
    project: Project, prediction_results: Dict[str, Any]
) -> Dict[str, Any]:
    """Compute unit economics, monthly profit, payback and break-even."""
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    subsidy = clamp(
        float(prediction_results.get("platform_subsidy_rate", project.platform_subsidy_rate)),
        0.0,
        1.0,
    )
    price = project.avg_item_price * (1.0 - subsidy)

    ratios = variable_cost_ratios(project, daily_orders)
    unit_costs = {name: price * ratio for name, ratio in ratios.items()}
    unit_variable = sum(unit_costs.values())
    unit_contribution = price - unit_variable
    contribution_margin = unit_contribution / price if price > 0 else 0.0

    fixed_breakdown = monthly_fixed_cost_breakdown(project)
    fixed_total = sum(fixed_breakdown.values())

    monthly_revenue = daily_orders * price * DAYS_PER_MONTH
    monthly_variable = monthly_revenue * sum(ratios.values())
    monthly_net = monthly_revenue - monthly_variable - fixed_total
    cogs = monthly_revenue * (ratios["ingredient"] + ratios["packaging"])
    gross_margin = (monthly_revenue - cogs) / monthly_revenue if monthly_revenue > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif monthly_net <= 0:
        payback = PAYBACK_NEVER
    else:
        payback = project.initial_investment / monthly_net

    break_even = _find_break_even(project, price, fixed_total, _scan_limit(daily_orders))

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": monthly_net,
        "payback_period_months": payback,
        "daily_net_profit": monthly_net / DAYS_PER_MONTH,
        "contribution_margin": contribution_margin,
        "unit_contribution": unit_contribution,
        "unit_cost_breakdown": unit_costs,
        "variable_cost_ratios": ratios,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fixed_breakdown,
        "break_even_daily_orders": break_even,
    }


def project_profit_at_volume(
    project: Project, analysis_results: Dict[str, Any], daily_orders: float
) -> Dict[str, float]:
    """Monthly revenue, cost and net profit at an arbitrary daily volume."""
    price = float(analysis_results["avg_item_price"])
    fixed_total = float(analysis_results["monthly_fixed_costs"])
    revenue, cost = _profit_components(project, price, fixed_total, float(daily_orders))
    return {
        "daily_orders": float(daily_orders),
        "monthly_revenue": revenue,
        "monthly_total_cost": cost,
        "monthly_net_profit": revenue - cost,
    }


def scenario_analysis(
    project: Project,
    analysis_results: Dict[str, Any],
    scales: Tuple[float, ...] = SCENARIO_SCALES,
) -> List[Dict[str, Any]]:
    """Profit outcomes for order volume scenarios relative to the forecast."""
    base_orders = float(analysis_results["predicted_daily_orders"])
    scenarios = []
    for scale in scales:
        result = project_profit_at_volume(project, analysis_results, base_orders * scale)
        result["scenario"] = f"{scale:.0%} of forecast"
        result["scale"] = scale
        scenarios.append(result)
    return scenarios


def build_break_even_curve(
    project: Project, analysis_results: Dict[str, Any], points: int = 60
) -> Dict[str, Any]:
    """Revenue and total cost curves across daily order volumes."""
    base_orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    fixed_total = float(analysis_results["monthly_fixed_costs"])
    upper = max(base_orders * 2.0, 10.0)
    orders_axis = [upper * i / points for i in range(points + 1)]
    revenue_axis = []
    cost_axis = []
    for orders in orders_axis:
        revenue, cost = _profit_components(project, price, fixed_total, orders)
        revenue_axis.append(revenue)
        cost_axis.append(cost)
    return {
        "orders": orders_axis,
        "revenue": revenue_axis,
        "total_cost": cost_axis,
        "break_even_daily_orders": float(analysis_results["break_even_daily_orders"]),
    }


def _build_suggestions(
    project: Project, ref: Dict[str, Any], sensitivity: List[Tuple[str, float]]
) -> List[str]:
    suggestions: List[str] = []
    net = float(ref["net_profit"])
    payback = float(ref["payback_period_months"])
    margin = float(ref["gross_profit_margin"])
    revenue = float(ref["monthly_revenue"])
    orders = float(ref["predicted_daily_orders"])
    break_even = float(ref["break_even_daily_orders"])

    if net <= 0:
        suggestions.append(
            "Monthly net profit is negative under current assumptions: reduce fixed costs "
            "(rent, labour, marketing) or raise order volume before opening."
        )
    elif payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark: reduce the initial investment "
            "or improve margins."
        )
    if margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin of {margin:.1%} is below the {GROSS_MARGIN_BENCHMARK:.0%} "
            "benchmark: negotiate ingredient purchasing and tighten portioning or pricing."
        )
    if revenue > 0:
        rent_share = project.monthly_rent / revenue
        labor_share = project.monthly_labor_cost / revenue
        if rent_share > RENT_SHARE_BENCHMARK:
            suggestions.append(
                f"Rent equals {rent_share:.1%} of revenue (benchmark {RENT_SHARE_BENCHMARK:.0%}): "
                "consider a smaller premises or a rent-sharing arrangement."
            )
        if labor_share > LABOR_SHARE_BENCHMARK:
            suggestions.append(
                f"Core labour equals {labor_share:.1%} of revenue (benchmark "
                f"{LABOR_SHARE_BENCHMARK:.0%}): optimise staffing rosters at peak periods."
            )
    if math.isfinite(break_even) and orders > 0 and orders < break_even * 1.2:
        suggestions.append(
            f"Forecast volume ({orders:.0f} orders/day) leaves less than a 20% safety margin "
            f"over break-even ({break_even:.0f} orders/day): invest in traffic and conversion."
        )
    if project.platform_subsidy_rate > 0.10:
        suggestions.append(
            "Platform subsidy above 10% erodes margin on every order; review subsidy campaigns."
        )
    if sensitivity:
        top_name, top_impact = sensitivity[0]
        suggestions.append(
            f"Most sensitive driver is {top_name}: a {SENSITIVITY_STEP:.0%} increase changes "
            f"monthly net profit by {top_impact:+,.2f}; prioritise managing it."
        )
    if not suggestions:
        suggestions.append(
            "Current assumptions are within benchmarks; proceed with a pilot and monitor "
            "actual order volumes weekly."
        )
    return suggestions


def perform_sensitivity_analysis(
    project: Project, analysis_results: Dict[str, Any]
) -> Dict[str, Any]:
    """Rank drivers by the monthly net profit impact of a +10% change, and suggest actions."""
    base_prediction = predict_daily_orders(project)
    base_analysis = analyze_costs_and_profits(project, base_prediction)
    base_net = float(base_analysis["net_profit"])

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        current = float(getattr(project, factor))
        changed = project.with_changes(**{factor: current * (1.0 + SENSITIVITY_STEP)})
        changed_analysis = analyze_costs_and_profits(changed, predict_daily_orders(changed))
        impact = float(changed_analysis["net_profit"]) - base_net
        impacts.append((factor, round(impact, 2)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    reference = dict(base_analysis)
    reference.update(
        {key: value for key, value in analysis_results.items() if key in base_analysis}
    )
    suggestions = _build_suggestions(project, reference, impacts)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
