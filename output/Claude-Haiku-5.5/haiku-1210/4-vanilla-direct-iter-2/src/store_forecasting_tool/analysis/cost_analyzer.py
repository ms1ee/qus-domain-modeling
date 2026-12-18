"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project

DAYS_PER_MONTH: int = 30
DEPRECIATION_MONTHS: int = 36
PAYBACK_NOT_REACHED: float = -1.0
BREAK_EVEN_NOT_REACHED: float = -1.0
SENSITIVITY_SHOCK: float = 0.10

# (monthly order threshold, discount) checked from the highest threshold down
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = (
    (6000.0, 0.05),
    (3000.0, 0.03),
    (1500.0, 0.015),
)
# (monthly order threshold, platform fee reduction) for delivery subsidies
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = (
    (3000.0, 0.20),
    (1500.0, 0.10),
)

COST_INPUT_FIELDS: tuple[str, ...] = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
)

SENSITIVITY_FACTORS: tuple[str, ...] = (
    "predicted_daily_orders",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
)


def build_cost_inputs(project: Project) -> dict[str, float]:
    """Extract the cost-related parameters of a project."""
    return {field: float(getattr(project, field)) for field in COST_INPUT_FIELDS}


def _tier_value(volume: float, tiers: tuple[tuple[float, float], ...]) -> float:
    for threshold, value in tiers:
        if volume >= threshold:
            return value
    return 0.0


def calculate_monthly_economics(
    unit_price: float, daily_orders: float, inputs: dict[str, float]
) -> dict[str, float]:
    """Compute monthly revenue, costs and profit for a given price and order volume."""
    monthly_orders = max(0.0, daily_orders) * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    bulk_discount = _tier_value(monthly_orders, INGREDIENT_BULK_TIERS)
    delivery_reduction = _tier_value(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient = revenue * inputs["ingredient_cost_ratio"] * (1.0 - bulk_discount)
    packaging = revenue * inputs["packaging_cost_ratio"]
    commission = revenue * inputs["commission_rate"]
    platform = revenue * inputs["platform_fee_rate"] * (1.0 - delivery_reduction)
    variable = ingredient + packaging + commission + platform

    depreciation = inputs["initial_investment"] / DEPRECIATION_MONTHS
    rent = inputs["monthly_rent"]
    labor = inputs["monthly_labor_cost"]
    marketing = inputs["monthly_marketing_cost"]
    fixed = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient - packaging
    net_profit = revenue - variable - fixed
    return {
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform,
        "variable_cost": variable,
        "depreciation": depreciation,
        "rent": rent,
        "labor_cost": labor,
        "marketing_cost": marketing,
        "fixed_cost": fixed,
        "total_cost": variable + fixed,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "ingredient_bulk_discount": bulk_discount,
        "delivery_subsidy_reduction": delivery_reduction,
    }


def find_break_even_daily_orders(unit_price: float, inputs: dict[str, float]) -> float:
    """Smallest daily order volume with non-negative monthly net profit (bisection).

    Returns ``BREAK_EVEN_NOT_REACHED`` when the store never breaks even within the search range.
    """
    def net(orders: float) -> float:
        return calculate_monthly_economics(unit_price, orders, inputs)["net_profit"]

    if net(0.0) >= 0:
        return 0.0
    upper = 1_000_000.0
    if net(upper) < 0:
        return BREAK_EVEN_NOT_REACHED
    lower = 0.0
    for _ in range(80):
        mid = (lower + upper) / 2.0
        if net(mid) >= 0:
            upper = mid
        else:
            lower = mid
    return round(upper, 2)


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Compute KPIs, cost structure and break-even data. No returned value is ``None``."""
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    unit_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    inputs = build_cost_inputs(project)
    econ = calculate_monthly_economics(unit_price, daily_orders, inputs)

    revenue = econ["revenue"]
    gross_margin = econ["gross_profit"] / revenue if revenue > 0 else 0.0
    net_profit = econ["net_profit"]
    cash_flow = net_profit + econ["depreciation"]
    payback = project.initial_investment / cash_flow if cash_flow > 0 else PAYBACK_NOT_REACHED

    variable_ratio = (
        inputs["ingredient_cost_ratio"]
        + inputs["packaging_cost_ratio"]
        + inputs["commission_rate"]
        + inputs["platform_fee_rate"]
    )
    variable_per_order = unit_price * variable_ratio
    contribution_per_order = unit_price - variable_per_order

    break_even = find_break_even_daily_orders(unit_price, inputs)
    break_even_revenue = (
        break_even * DAYS_PER_MONTH * unit_price if break_even >= 0 else BREAK_EVEN_NOT_REACHED
    )

    category_contribution = {
        name: round(contribution_per_order * ratio, 4)
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": round(daily_orders, 4),
        "avg_item_price": round(unit_price, 4),
        "monthly_orders": round(econ["monthly_orders"], 4),
        "monthly_revenue": round(revenue, 4),
        "gross_profit_margin": round(gross_margin, 6),
        "gross_profit": round(econ["gross_profit"], 4),
        "net_profit": round(net_profit, 4),
        "payback_period_months": round(payback, 4),
        "variable_costs": round(econ["variable_cost"], 4),
        "fixed_costs": round(econ["fixed_cost"], 4),
        "variable_cost_per_order": round(variable_per_order, 4),
        "contribution_per_order": round(contribution_per_order, 4),
        "break_even_daily_orders": round(break_even, 4),
        "break_even_monthly_revenue": round(break_even_revenue, 4),
        "ingredient_bulk_discount": econ["ingredient_bulk_discount"],
        "delivery_subsidy_reduction": econ["delivery_subsidy_reduction"],
        "cost_breakdown": {
            "fixed": {
                "rent": round(econ["rent"], 4),
                "labor": round(econ["labor_cost"], 4),
                "marketing": round(econ["marketing_cost"], 4),
                "equipment_depreciation": round(econ["depreciation"], 4),
            },
            "variable": {
                "ingredients": round(econ["ingredient_cost"], 4),
                "packaging": round(econ["packaging_cost"], 4),
                "commission": round(econ["commission_cost"], 4),
                "platform_fee": round(econ["platform_fee_cost"], 4),
            },
        },
        "category_contribution": category_contribution,
        "daily_order_curve": prediction_results.get("daily_order_curve", []),
        "period_factors": prediction_results.get("period_factors", {}),
    }


def _shocked(
    factor: str, orders: float, price: float, inputs: dict[str, float], multiplier: float
) -> tuple[float, float, dict[str, float]]:
    shocked_inputs = dict(inputs)
    if factor == "predicted_daily_orders":
        orders *= multiplier
    elif factor == "avg_item_price":
        price *= multiplier
    else:
        shocked_inputs[factor] = shocked_inputs[factor] * multiplier
    return orders, price, shocked_inputs


def _build_suggestions(
    project: Project, results: dict[str, Any], ranking: list[tuple[str, float]]
) -> list[str]:
    revenue = float(results.get("monthly_revenue", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))
    payback = float(results.get("payback_period_months", PAYBACK_NOT_REACHED))
    break_even = float(results.get("break_even_daily_orders", BREAK_EVEN_NOT_REACHED))

    candidates: list[str] = []
    if project.ingredient_cost_ratio > 0.38:
        candidates.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.0%} is above the 38% benchmark: "
            "renegotiate supplier contracts, tighten portion control and use bulk purchasing tiers."
        )
    if project.packaging_cost_ratio > 0.08:
        candidates.append(
            f"Packaging cost ratio {project.packaging_cost_ratio:.0%} exceeds the 8% benchmark: "
            "standardize packaging and consider lower-cost suppliers."
        )
    if revenue > 0:
        rent_share = project.monthly_rent / revenue
        labor_share = project.monthly_labor_cost / revenue
        marketing_share = project.monthly_marketing_cost / revenue
        if rent_share > 0.12:
            candidates.append(
                f"Rent takes {rent_share:.0%} of revenue: review lease terms or target higher-traffic sites."
            )
        if labor_share > 0.25:
            candidates.append(
                f"Labor takes {labor_share:.0%} of revenue: optimize shift scheduling using the weekday/weekend demand curve."
            )
        if marketing_share > 0.06:
            candidates.append(
                f"Marketing takes {marketing_share:.0%} of revenue: shift spend toward channels with the best conversion."
            )
    if project.commission_rate + project.platform_fee_rate > 0.25:
        candidates.append(
            "Commission and platform fees exceed 25% of revenue: negotiate platform terms or grow direct orders."
        )
    if payback < 0:
        candidates.append(
            "The store does not pay back under current assumptions: revisit pricing, costs or initial investment."
        )
    elif payback > 24:
        candidates.append(
            f"Payback period of {payback:.1f} months is long: reduce initial investment or raise order volume."
        )
    if break_even < 0 or break_even > orders:
        if break_even >= 0:
            candidates.append(
                f"Daily orders ({orders:.1f}) are below the break-even level ({break_even:.1f}): "
                "invest in traffic and order-conversion initiatives."
            )
        else:
            candidates.append(
                "The store cannot reach break-even at any realistic volume: review the cost structure first."
            )
    if project.conversion_rate < 0.15:
        candidates.append(
            f"In-store conversion of {project.conversion_rate:.0%} is low: improve menu presentation and service speed."
        )
    if ranking:
        top_factor, top_value = ranking[0]
        candidates.append(
            f"'{top_factor}' is the most sensitive profit driver (swing {top_value:,.2f} per month): "
            "monitor and manage it closely."
        )

    fillers = [
        "Adjust the category mix toward higher-margin categories to lift unit contribution.",
        "Align staffing with the weekday, weekend and holiday demand curve to control labor cost.",
        "Use platform subsidy campaigns selectively, since they reduce unit price and margin.",
    ]
    suggestions = candidates[:5]
    for filler in fillers:
        if len(suggestions) >= 3:
            break
        if filler not in suggestions:
            suggestions.append(filler)
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank factors by their impact on monthly net profit and generate suggestions.

    ``sensitivity_analysis`` is a list of ``(factor name, impact)`` pairs, where impact is the
    absolute monthly net profit swing when the factor moves by -/+10%, sorted by impact.
    """
    inputs = build_cost_inputs(project)
    orders = float(analysis_results.get("predicted_daily_orders", 0.0))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))

    ranking: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        nets: list[float] = []
        for multiplier in (1.0 - SENSITIVITY_SHOCK, 1.0 + SENSITIVITY_SHOCK):
            o, p, i = _shocked(factor, orders, price, inputs, multiplier)
            nets.append(calculate_monthly_economics(p, o, i)["net_profit"])
        ranking.append((factor, round(abs(nets[1] - nets[0]), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"sensitivity_analysis": ranking, "suggestions": suggestions}
