"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any

from ..core.project_models import CostTier, Project

OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYS_BACK_MONTHS = 999.0
SENSITIVITY_CHANGE = 0.10
TARGET_GROSS_MARGIN = 0.55
TARGET_PAYBACK_MONTHS = 24.0

SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("Daily order volume", "daily_order_volume"),
    ("Customer unit price", "customer_unit_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
)


def _cost_params(project: Project) -> dict[str, float]:
    return {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "initial_investment": project.initial_investment,
    }


def _select_tier(tiers: list[CostTier], monthly_revenue: float) -> CostTier | None:
    qualifying = [t for t in tiers if monthly_revenue >= t.threshold]
    if not qualifying:
        return None
    return max(qualifying, key=lambda t: t.threshold)


def _cost_model(daily_orders: float, unit_price: float, params: dict[str, float],
                tiers: list[CostTier]) -> dict[str, Any]:
    """Compute monthly financials for a given operating scenario."""
    monthly_orders = max(daily_orders, 0.0) * OPERATING_DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    tier = _select_tier(tiers, revenue)
    discount = tier.discount_rate if tier else 0.0
    subsidy_income = tier.subsidy_amount if tier else 0.0

    ingredient_ratio = params["ingredient_cost_ratio"] * (1.0 - discount)
    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * params["packaging_cost_ratio"]
    commission_cost = revenue * params["commission_rate"]
    platform_fee_cost = revenue * params["platform_fee_rate"]
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost
    variable_ratio = ingredient_ratio + params["packaging_cost_ratio"] + params["commission_rate"] + params["platform_fee_rate"]

    depreciation = params["initial_investment"] / DEPRECIATION_MONTHS
    rent = params["monthly_rent"]
    labor = params["monthly_labor_cost"]
    marketing = params["monthly_marketing_cost"]
    fixed_costs = rent + labor + marketing + depreciation

    gross_profit = revenue - variable_costs
    net_profit = gross_profit - fixed_costs + subsidy_income
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    unit_contribution = unit_price * (1.0 - variable_ratio)

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "variable_cost_ratio": variable_ratio,
        "variable_costs_monthly": variable_costs,
        "fixed_costs_monthly": fixed_costs,
        "subsidy_income_monthly": subsidy_income,
        "gross_profit_monthly": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "unit_contribution": unit_contribution,
        "cost_items": [
            {"name": "Ingredients", "behavior": "variable", "monthly_amount": ingredient_cost},
            {"name": "Packaging", "behavior": "variable", "monthly_amount": packaging_cost},
            {"name": "Commission", "behavior": "variable", "monthly_amount": commission_cost},
            {"name": "Platform fee", "behavior": "variable", "monthly_amount": platform_fee_cost},
            {"name": "Rent", "behavior": "fixed", "monthly_amount": rent},
            {"name": "Equipment depreciation", "behavior": "fixed", "monthly_amount": depreciation},
            {"name": "Core personnel salaries", "behavior": "fixed", "monthly_amount": labor},
            {"name": "Promotional expenses", "behavior": "fixed", "monthly_amount": marketing},
        ],
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze cost structure and profitability for the forecast results.

    Keys always present (never None):
        predicted_daily_orders, avg_item_price (customer unit price after subsidy),
        gross_profit_margin (fraction), net_profit (CNY per month),
        payback_period_months (999.0 when the store never pays back),
    plus supporting fields used by break-even and reporting.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(
        prediction_results.get(
            "customer_unit_price",
            project.avg_item_price * (1.0 - project.platform_subsidy_rate),
        )
    )
    tiers = list(project.cost_tiers)
    model = _cost_model(daily_orders, unit_price, _cost_params(project), tiers)

    net_profit = model["net_profit"]
    if net_profit > 0:
        payback = project.initial_investment / net_profit
    elif project.initial_investment == 0:
        payback = 0.0
    else:
        payback = NEVER_PAYS_BACK_MONTHS

    revenue = model["monthly_revenue"]
    category_contributions = {
        name: model["unit_contribution"] * proportion
        for name, proportion in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": model["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": float(min(payback, NEVER_PAYS_BACK_MONTHS)),
        "monthly_orders": model["monthly_orders"],
        "monthly_revenue": revenue,
        "gross_profit_monthly": model["gross_profit_monthly"],
        "variable_costs_monthly": model["variable_costs_monthly"],
        "fixed_costs_monthly": model["fixed_costs_monthly"],
        "subsidy_income_monthly": model["subsidy_income_monthly"],
        "variable_cost_ratio": model["variable_cost_ratio"],
        "unit_contribution": model["unit_contribution"],
        "category_contributions": category_contributions,
        "cost_items": model["cost_items"],
        "initial_investment": project.initial_investment,
    }


def _net_with_shift(base_orders: float, base_price: float, params: dict[str, float],
                    tiers: list[CostTier], key: str, multiplier: float) -> float:
    orders = base_orders
    price = base_price
    shifted = dict(params)
    if key == "daily_order_volume":
        orders *= multiplier
    elif key == "customer_unit_price":
        price *= multiplier
    else:
        shifted[key] *= multiplier
    return _cost_model(orders, price, shifted, tiers)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank profit drivers by impact and generate improvement suggestions.

    Returns:
        "sensitivity_analysis": list of (factor name, impact) pairs sorted by impact
            descending. Impact is the average absolute change in monthly net profit (CNY)
            for a +/-10% change in the factor.
        "suggestions": list of 3-5 actionable improvement suggestions (str).
    """
    base_orders = float(analysis_results["predicted_daily_orders"])
    base_price = float(analysis_results["avg_item_price"])
    params = _cost_params(project)
    tiers = list(project.cost_tiers)

    ranking: list[tuple[str, float]] = []
    for display_name, key in SENSITIVITY_FACTORS:
        net_low = _net_with_shift(base_orders, base_price, params, tiers, key, 1.0 - SENSITIVITY_CHANGE)
        net_high = _net_with_shift(base_orders, base_price, params, tiers, key, 1.0 + SENSITIVITY_CHANGE)
        impact = abs(net_high - net_low) / 2.0
        ranking.append((display_name, round(impact, 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {
        "sensitivity_analysis": ranking,
        "suggestions": suggestions,
    }


def _build_suggestions(project: Project, results: dict, ranking: list[tuple[str, float]]) -> list[str]:
    revenue = float(results.get("monthly_revenue", 0.0))
    net_profit = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", NEVER_PAYS_BACK_MONTHS))
    margin = float(results.get("gross_profit_margin", 0.0))
    daily_orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = calculate_break_even(project, results)
    be_daily = break_even["break_even_daily_orders"]

    candidates: list[str] = []
    if margin < TARGET_GROSS_MARGIN:
        candidates.append(
            f"Gross profit margin is {margin:.1%}, below the {TARGET_GROSS_MARGIN:.0%} target: "
            "negotiate bulk ingredient contracts and review menu pricing to lift unit contribution."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue
        delivery_ratio = project.commission_rate + project.platform_fee_rate
        if rent_ratio > 0.12:
            candidates.append(
                f"Rent equals {rent_ratio:.1%} of revenue (benchmark <= 12%): renegotiate the lease "
                "or consider relocating within the business district."
            )
        if labor_ratio > 0.25:
            candidates.append(
                f"Labor cost equals {labor_ratio:.1%} of revenue (benchmark <= 25%): align shift "
                "scheduling with weekday, weekend and holiday demand peaks."
            )
        if marketing_ratio > 0.08:
            candidates.append(
                f"Promotional spend equals {marketing_ratio:.1%} of revenue (benchmark <= 8%): shift "
                "budget toward low-cost private-domain channels."
            )
        if delivery_ratio > 0.22:
            candidates.append(
                f"Commission and platform fees total {delivery_ratio:.1%} of revenue: grow direct "
                "orders and negotiate better platform commission tiers."
            )
    if project.platform_subsidy_rate > 0.08:
        candidates.append(
            f"Platform subsidy rate of {project.platform_subsidy_rate:.1%} erodes the customer price: "
            "limit subsidy campaigns to peak periods."
        )
    if math.isfinite(be_daily) and daily_orders < be_daily:
        candidates.append(
            f"Current demand ({daily_orders:.1f} orders/day) is below break-even ({be_daily:.1f} orders/day): "
            "increase exposure and in-store conversion."
        )
    if net_profit <= 0 or payback >= TARGET_PAYBACK_MONTHS:
        candidates.append(
            "The store does not reach a payback period within "
            f"{TARGET_PAYBACK_MONTHS:.0f} months: raise order volume or reduce fixed costs before investing further."
        )
    if project.conversion_rate < 0.25:
        candidates.append(
            f"In-store conversion rate of {project.conversion_rate:.1%} is low: optimize the category "
            "mix and product display to raise category match."
        )

    if ranking:
        top_name, top_impact = ranking[0]
        fallbacks = [
            f"Focus management attention on '{top_name}', the most sensitive profit driver "
            f"(a 10% change moves monthly net profit by about CNY {top_impact:,.0f}).",
            "Use the weekday, weekend and holiday fluctuation curves to schedule staffing and "
            "inventory ahead of demand peaks.",
            "Track conversion rate and customer unit price weekly against industry benchmarks.",
        ]
    else:
        fallbacks = [
            "Use the weekday, weekend and holiday fluctuation curves to schedule staffing and inventory.",
            "Track conversion rate and customer unit price weekly against industry benchmarks.",
            "Review the cost structure every quarter.",
        ]

    combined = candidates + fallbacks
    return combined[:5]


def calculate_break_even(project: Project, analysis_results: dict) -> dict:
    """Break-even (cost-volume-profit) analysis based on analysis results.

    Break-even volumes are infinite when the unit contribution is not positive.
    Scenarios are daily values across order volumes for charting.
    """
    unit_price = float(analysis_results["avg_item_price"])
    unit_contribution = float(analysis_results["unit_contribution"])
    fixed_net_monthly = float(analysis_results["fixed_costs_monthly"]) - float(
        analysis_results["subsidy_income_monthly"]
    )
    current_daily = float(analysis_results["predicted_daily_orders"])
    fixed_daily = max(fixed_net_monthly, 0.0) / OPERATING_DAYS_PER_MONTH
    variable_per_order = unit_price - unit_contribution

    if unit_contribution > 0:
        be_monthly_orders = max(fixed_net_monthly, 0.0) / unit_contribution
        be_daily_orders = be_monthly_orders / OPERATING_DAYS_PER_MONTH
    else:
        be_monthly_orders = math.inf
        be_daily_orders = math.inf
    be_daily_revenue = be_daily_orders * unit_price if math.isfinite(be_daily_orders) else math.inf
    be_monthly_revenue = be_monthly_orders * unit_price if math.isfinite(be_monthly_orders) else math.inf

    if current_daily > 0:
        margin_of_safety = (current_daily - be_daily_orders) / current_daily if math.isfinite(be_daily_orders) else 0.0
    else:
        margin_of_safety = 0.0

    reference = current_daily * 1.6
    if math.isfinite(be_daily_orders):
        reference = max(reference, be_daily_orders * 1.2)
    max_volume = max(reference, 1.0)

    scenarios: list[dict[str, float]] = []
    steps = 20
    for i in range(steps + 1):
        volume = max_volume * i / steps
        revenue = volume * unit_price
        total_cost = fixed_daily + volume * variable_per_order
        scenarios.append(
            {
                "daily_orders": volume,
                "revenue": revenue,
                "total_cost": total_cost,
                "profit": revenue - total_cost,
            }
        )

    return {
        "unit_price": unit_price,
        "unit_contribution": unit_contribution,
        "fixed_costs_net_monthly": fixed_net_monthly,
        "current_daily_orders": current_daily,
        "break_even_monthly_orders": be_monthly_orders,
        "break_even_daily_orders": be_daily_orders,
        "break_even_monthly_revenue": be_monthly_revenue,
        "break_even_daily_revenue": be_daily_revenue,
        "margin_of_safety": margin_of_safety,
        "scenarios": scenarios,
    }
