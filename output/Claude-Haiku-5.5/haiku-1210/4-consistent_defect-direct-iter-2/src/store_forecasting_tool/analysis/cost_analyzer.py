"""Cost structure, profit, break-even, sensitivity and optimization analysis."""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import Project
from ..core.validation import GROSS_MARGIN_BENCHMARK, PAYBACK_BENCHMARK_MONTHS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
NO_VALUE_CAP = 999999.0
SENSITIVITY_DELTA = 0.10

# (monthly order threshold, ingredient discount) - bulk purchasing tiers, highest first
BULK_INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((9000.0, 0.08), (6000.0, 0.05))
# (monthly order threshold, platform fee reduction) - delivery subsidy tiers, highest first
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = ((4500.0, 0.20),)

# Parameters in the fixed order of entry (matches Project field order)
SENSITIVITY_FACTORS: Tuple[str, ...] = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
)


def tier_adjustments(monthly_orders: float) -> Tuple[float, float]:
    """Return (ingredient discount, platform fee reduction) for a monthly order volume."""
    ingredient_discount = 0.0
    for threshold, discount in BULK_INGREDIENT_TIERS:
        if monthly_orders >= threshold:
            ingredient_discount = discount
            break
    fee_reduction = 0.0
    for threshold, reduction in DELIVERY_SUBSIDY_TIERS:
        if monthly_orders >= threshold:
            fee_reduction = reduction
            break
    return ingredient_discount, fee_reduction


def unit_economics(project: Project, monthly_orders: float, unit_price: float) -> Dict[str, float]:
    """Per-order economics. Fixed/variable split: food and packaging scale with list price."""
    ingredient_discount, fee_reduction = tier_adjustments(monthly_orders)
    list_price = project.avg_item_price
    ingredient = project.ingredient_cost_ratio * list_price * (1.0 - ingredient_discount)
    packaging = project.packaging_cost_ratio * list_price
    commission = project.commission_rate * unit_price
    platform = project.platform_fee_rate * unit_price * (1.0 - fee_reduction)
    cogs = ingredient + packaging
    variable = cogs + commission + platform
    return {
        "unit_price": unit_price,
        "cogs_per_order": cogs,
        "variable_cost_per_order": variable,
        "unit_contribution": unit_price - variable,
        "gross_profit_per_order": unit_price - cogs,
        "ingredient_discount": ingredient_discount,
        "platform_fee_reduction": fee_reduction,
    }


def fixed_cost_breakdown(project: Project) -> Dict[str, float]:
    """Monthly fixed costs: rent, core labor, marketing and equipment depreciation."""
    return {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": max(project.initial_investment, 0.0) / DEPRECIATION_MONTHS,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly profitability, gross margin, payback and break-even figures."""
    daily_orders = max(float(prediction_results.get("predicted_daily_orders", 0.0)), 0.0)
    unit_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    monthly_orders = daily_orders * DAYS_PER_MONTH

    economics = unit_economics(project, monthly_orders, unit_price)
    fixed = fixed_cost_breakdown(project)
    fixed_total = sum(fixed.values())
    depreciation = fixed["depreciation"]

    monthly_revenue = monthly_orders * unit_price
    monthly_gross_profit = monthly_orders * economics["gross_profit_per_order"]
    gross_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    monthly_variable = monthly_orders * economics["variable_cost_per_order"]

    contribution = economics["unit_contribution"]
    net_profit = monthly_orders * contribution - fixed_total
    cash_flow = net_profit + depreciation

    investment = max(project.initial_investment, 0.0)
    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = min(investment / cash_flow, PAYBACK_CAP_MONTHS)
    else:
        payback = PAYBACK_CAP_MONTHS

    if contribution > 0:
        break_even_monthly = min(fixed_total / contribution, NO_VALUE_CAP)
    else:
        break_even_monthly = NO_VALUE_CAP

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "list_price": project.avg_item_price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fixed,
        "unit_contribution": contribution,
        "variable_cost_per_order": economics["variable_cost_per_order"],
        "cogs_per_order": economics["cogs_per_order"],
        "cash_flow_monthly": cash_flow,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_monthly / DAYS_PER_MONTH,
        "break_even_monthly_revenue": break_even_monthly * unit_price,
        "ingredient_discount": economics["ingredient_discount"],
        "platform_fee_reduction": economics["platform_fee_reduction"],
        "initial_investment": investment,
    }


def build_break_even_table(project: Project, analysis_results: dict, points: int = 25) -> List[dict]:
    """Revenue, cost and profit for a range of monthly order volumes (break-even scenarios)."""
    unit_price = float(analysis_results["avg_item_price"])
    fixed_total = float(analysis_results["monthly_fixed_costs"])
    current_monthly = float(analysis_results["monthly_orders"])
    break_even = float(analysis_results["break_even_monthly_orders"])

    upper = max(current_monthly * 2.0, 100.0)
    if break_even < NO_VALUE_CAP:
        upper = max(upper, break_even * 1.5)

    rows: List[dict] = []
    for step in range(points + 1):
        orders = upper * step / points
        economics = unit_economics(project, orders, unit_price)
        revenue = orders * unit_price
        total_cost = fixed_total + orders * economics["variable_cost_per_order"]
        rows.append(
            {
                "monthly_orders": orders,
                "revenue": revenue,
                "total_cost": total_cost,
                "profit": revenue - total_cost,
            }
        )
    return rows


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank parameters by impact on net profit and produce improvement suggestions.

    sensitivity_analysis: list of (factor name, impact) sorted by impact (descending),
    where impact = average absolute change in monthly net profit for a +/-10% change.
    """
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        up_project = replace(project, **{factor: base_value * (1.0 + SENSITIVITY_DELTA)})
        down_project = replace(project, **{factor: base_value * (1.0 - SENSITIVITY_DELTA)})
        up_profit = _net_profit_for(up_project)
        down_profit = _net_profit_for(down_project)
        impact = abs(up_profit - down_profit) / 2.0
        ranking.append((factor, float(impact)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    candidates: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", 0.0))
    fee_reduction = float(results.get("platform_fee_reduction", 0.0))

    if gross_margin < GROSS_MARGIN_BENCHMARK:
        candidates.append(
            f"Gross margin is {gross_margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark: "
            f"tighten portioning and renegotiate ingredient supply "
            f"(ingredient cost ratio {project.ingredient_cost_ratio:.1%})."
        )
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.30:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue: align core staffing with the "
                f"weekday and weekend order curves to reduce idle hours."
            )
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.12:
            candidates.append(
                f"Rent is {rent_ratio:.1%} of revenue: negotiate lease terms or consider a "
                f"lower-cost location."
            )
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > 0.08:
            candidates.append(
                f"Marketing spend is {marketing_ratio:.1%} of revenue: shift budget toward "
                f"channels with the highest order conversion."
            )
    channel_cost = project.commission_rate + project.platform_fee_rate * (1.0 - fee_reduction)
    if channel_cost > 0.20:
        candidates.append(
            f"Platform commission and fees total {channel_cost:.1%} of revenue: negotiate "
            f"commission rates and grow private-domain orders."
        )
    if payback >= PAYBACK_BENCHMARK_MONTHS:
        candidates.append(
            f"Payback period is {payback:.1f} months, above the {PAYBACK_BENCHMARK_MONTHS:.0f}-month "
            f"target: increase order volume or reduce the initial investment."
        )
    if ranking:
        candidates.append(
            f"Profit is most sensitive to '{ranking[0][0]}': place this parameter under "
            f"close monitoring and control."
        )

    fallbacks = [
        "Track weekday, weekend and holiday order curves and schedule inventory accordingly.",
        "Pilot a limited platform subsidy campaign and measure the real price elasticity.",
        "Review the category mix to lift in-store conversion for high-demand categories.",
    ]
    suggestions = candidates[:5]
    for item in fallbacks:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions[:5]
