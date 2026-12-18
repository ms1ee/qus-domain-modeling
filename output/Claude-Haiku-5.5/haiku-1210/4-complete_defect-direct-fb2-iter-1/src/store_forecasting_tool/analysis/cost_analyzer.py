"""Cost structure analysis, profit forecasting, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace

from ..core.project_models import Project
from .assumptions import get_assumptions
from .prediction_engine import predict_daily_orders

NEVER_PAYBACK_MONTHS = 999.0
NEVER_BREAK_EVEN_ORDERS = 999999.0

SENSITIVITY_FACTORS: list[tuple[str, str]] = [
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer flow"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
]
RATE_FIELDS = {
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}


def monthly_breakdown(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Monthly P&L for a given daily order volume.

    Fixed costs: rent, core labor, marketing and equipment depreciation.
    Variable costs: ingredients, packaging, commission and platform fees.
    Tiered structure: bulk ingredient discount and delivery fee subsidy by volume.
    """
    a = get_assumptions()
    orders = max(float(daily_orders), 0.0)
    unit_price = float(unit_price)
    list_price = float(project.avg_item_price)

    ingredient_ratio = float(project.ingredient_cost_ratio)
    platform_rate = float(project.platform_fee_rate)
    if orders >= a.bulk_purchase_threshold:
        ingredient_ratio *= 1.0 - a.bulk_ingredient_discount
    if orders >= a.delivery_subsidy_threshold:
        platform_rate *= 1.0 - a.delivery_fee_reduction

    ingredient_per_order = ingredient_ratio * list_price
    packaging_per_order = float(project.packaging_cost_ratio) * list_price
    commission_per_order = float(project.commission_rate) * unit_price
    platform_per_order = platform_rate * unit_price
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )

    monthly_orders = orders * a.days_per_month
    revenue = monthly_orders * unit_price
    ingredient_packaging = monthly_orders * (ingredient_per_order + packaging_per_order)
    commission_platform = monthly_orders * (commission_per_order + platform_per_order)
    variable_costs = ingredient_packaging + commission_platform
    gross_profit = revenue - ingredient_packaging

    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    depreciation = (
        float(project.initial_investment) / (a.depreciation_years * 12.0)
        if a.depreciation_years > 0
        else 0.0
    )
    fixed_costs = rent + labor + marketing + depreciation

    contribution = revenue - variable_costs
    net_profit = contribution - fixed_costs
    total_costs = variable_costs + fixed_costs

    return {
        "daily_orders": orders,
        "unit_price": unit_price,
        "revenue": revenue,
        "ingredient_packaging_cost": ingredient_packaging,
        "commission_platform_cost": commission_platform,
        "variable_costs": variable_costs,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_costs": fixed_costs,
        "total_costs": total_costs,
        "gross_profit": gross_profit,
        "contribution": contribution,
        "net_profit": net_profit,
        "variable_cost_per_order": variable_per_order,
        "unit_contribution": unit_price - variable_per_order,
    }


def find_break_even_orders(project: Project, unit_price: float, upper_bound: float) -> float:
    """Daily orders at which monthly net profit becomes non-negative.

    Returns NEVER_BREAK_EVEN_ORDERS when break-even is not reached within the bound.
    """
    upper = max(float(upper_bound), 100.0)
    steps = 2000
    prev_x = 0.0
    prev_net = monthly_breakdown(project, 0.0, unit_price)["net_profit"]
    if prev_net >= 0:
        return 0.0
    for i in range(1, steps + 1):
        x = upper * i / steps
        net = monthly_breakdown(project, x, unit_price)["net_profit"]
        if net >= 0:
            if net == prev_net:
                return x
            return prev_x + (x - prev_x) * (-prev_net) / (net - prev_net)
        prev_x, prev_net = x, net
    return NEVER_BREAK_EVEN_ORDERS


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute key profitability indicators.

    "avg_item_price" is the customer unit price after platform subsidy.
    "payback_period_months" is NEVER_PAYBACK_MONTHS (999.0) when the store never pays back.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results["effective_unit_price"])
    breakdown = monthly_breakdown(project, orders, unit_price)

    revenue = breakdown["revenue"]
    gross_margin = breakdown["gross_profit"] / revenue if revenue > 0 else 0.0
    net = breakdown["net_profit"]

    if float(project.initial_investment) <= 0:
        payback = 0.0
    elif net > 0:
        payback = float(project.initial_investment) / net
    else:
        payback = NEVER_PAYBACK_MONTHS

    break_even = find_break_even_orders(project, unit_price, max(orders * 4.0, 1000.0))
    contribution_ratio = breakdown["contribution"] / revenue if revenue > 0 else 0.0

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": unit_price,
        "list_price": float(project.avg_item_price),
        "gross_profit_margin": gross_margin,
        "net_profit": net,
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_variable_costs": breakdown["variable_costs"],
        "monthly_fixed_costs": breakdown["fixed_costs"],
        "unit_contribution": breakdown["unit_contribution"],
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even,
    }


def _net_profit_with_change(project: Project, field_name: str, factor: float) -> float:
    value = float(getattr(project, field_name)) * factor
    if field_name in RATE_FIELDS:
        value = min(max(value, 0.0), 1.0)
    changed = replace(project, **{field_name: value})
    prediction = predict_daily_orders(changed)
    return analyze_costs_and_profits(changed, prediction)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank drivers by monthly net profit swing for a +/-10% change.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list of (factor name, swing in CNY) sorted descending}
    """
    impacts: list[tuple[str, float]] = []
    for field_name, label in SENSITIVITY_FACTORS:
        low = _net_profit_with_change(project, field_name, 0.9)
        high = _net_profit_with_change(project, field_name, 1.1)
        impacts.append((label, abs(high - low)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(
    project: Project, results: dict, impacts: list[tuple[str, float]]
) -> list[str]:
    assumptions = get_assumptions()
    suggestions: list[str] = []

    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", NEVER_BREAK_EVEN_ORDERS))

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f} CNY). Raise daily orders or reduce fixed costs."
        )
    if payback >= NEVER_PAYBACK_MONTHS:
        suggestions.append(
            "The initial investment is not recovered under current assumptions; review rent, labor and marketing budgets."
        )
    elif payback > 24:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds 24 months; consider a lower initial investment."
        )
    if gross_margin < 0.6:
        suggestions.append(
            f"Gross profit margin ({gross_margin:.1%}) is below the 60% target; review ingredient and packaging costs."
        )
    if project.ingredient_cost_ratio > 0.35:
        suggestions.append(
            f"Ingredient cost ratio ({project.ingredient_cost_ratio:.2f}) exceeds the 0.35 benchmark; "
            f"negotiate bulk purchasing (discount tier at {assumptions.bulk_purchase_threshold:.0f} orders/day)."
        )
    if project.commission_rate + project.platform_fee_rate > 0.15:
        suggestions.append(
            "Channel commission and platform fees exceed 15% of revenue; renegotiate delivery platform terms."
        )
    if break_even < NEVER_BREAK_EVEN_ORDERS:
        if orders < break_even:
            suggestions.append(
                f"Forecast orders ({orders:.1f}/day) are below break-even ({break_even:.1f}/day)."
            )
        elif orders > 0:
            margin = (orders - break_even) / orders
            suggestions.append(
                f"Order volume is {margin:.1%} above the break-even point ({break_even:.1f}/day)."
            )
    else:
        suggestions.append("Break-even volume is not reachable with the current unit economics.")
    if assumptions.subsidy_rate > 0.05:
        suggestions.append(
            f"Platform subsidy of {assumptions.subsidy_rate:.1%} exceeds the 5% reference; review the subsidy budget."
        )
    if impacts:
        top_name, top_value = impacts[0]
        suggestions.append(
            f"Most sensitive driver: {top_name} (net profit swing {top_value:,.0f} CNY for +/-10%)."
        )
    if not suggestions:
        suggestions.append(
            "Economic indicators are within benchmark ranges; proceed with the operating plan."
        )
    return suggestions
