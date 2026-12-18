"""Cost structure, contribution, break-even, profit and sensitivity analysis."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Mapping, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_YEARS = 5
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 999999.0
# Bulk purchasing tiers: (minimum daily orders, ingredient cost discount).
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((600.0, 0.04), (300.0, 0.02))
# Delivery subsidy tier: per-order platform subsidy once daily orders reach the threshold.
DELIVERY_SUBSIDY_THRESHOLD = 400.0
DELIVERY_SUBSIDY_PER_ORDER = 0.5
SENSITIVITY_SHIFT = 0.10
SENSITIVITY_FACTORS = (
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
    "initial_investment",
    "platform_subsidy_rate",
    "price_elasticity",
)
GENERIC_SUGGESTIONS = (
    "Monitor weekend and holiday order peaks and align staffing rosters with the predicted fluctuation curve.",
    "Review the category mix to keep a balanced portfolio, which supports in-store conversion.",
    "Negotiate tiered ingredient purchasing contracts so that the store reaches the bulk-discount thresholds.",
    "Run targeted promotions to lift order conversion without deepening the platform price subsidy.",
)


def ingredient_discount_rate(daily_orders: float) -> float:
    """Bulk purchasing discount on ingredient costs for the given daily order volume."""
    for threshold, discount in INGREDIENT_BULK_TIERS:
        if daily_orders >= threshold:
            return discount
    return 0.0


def delivery_subsidy_per_order(daily_orders: float) -> float:
    """Delivery subsidy income per order once the volume threshold is reached."""
    return DELIVERY_SUBSIDY_PER_ORDER if daily_orders >= DELIVERY_SUBSIDY_THRESHOLD else 0.0


def monthly_fixed_costs(project: Project) -> Dict[str, float]:
    """Fixed monthly cost breakdown (rent, labor, marketing, equipment depreciation)."""
    return {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": float(project.initial_investment) / (DEPRECIATION_YEARS * 12),
    }


def unit_economics(project: Project, daily_orders: float) -> Dict[str, float]:
    """Per-order revenue, variable costs, gross profit and contribution."""
    price = float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))
    discount = ingredient_discount_rate(daily_orders)
    ingredient = price * float(project.ingredient_cost_ratio) * (1.0 - discount)
    packaging = price * float(project.packaging_cost_ratio)
    commission = price * float(project.commission_rate)
    platform = price * float(project.platform_fee_rate)
    subsidy = delivery_subsidy_per_order(daily_orders)
    variable = ingredient + packaging + commission + platform
    gross_profit = price - ingredient - packaging
    contribution = price - variable + subsidy
    return {
        "price": price,
        "ingredient_discount_rate": discount,
        "ingredient_cost": ingredient,
        "packaging_cost": packaging,
        "commission_cost": commission,
        "platform_fee_cost": platform,
        "delivery_subsidy": subsidy,
        "variable_cost": variable,
        "gross_profit": gross_profit,
        "contribution": contribution,
    }


def analyze_costs_and_profits(
    project: Project, prediction_results: Mapping[str, Any]
) -> Dict[str, Any]:
    """Compute profitability KPIs and break-even figures from the order forecast."""
    daily = max(float(prediction_results.get("daily_orders", 0.0)), 0.0)
    unit = unit_economics(project, daily)
    fixed_breakdown = monthly_fixed_costs(project)
    monthly_fixed = sum(fixed_breakdown.values())

    price = unit["price"]
    contribution = unit["contribution"]
    monthly_orders = daily * DAYS_PER_MONTH
    monthly_revenue = price * monthly_orders
    gross_margin = unit["gross_profit"] / price if price > 0 else 0.0
    monthly_contribution = contribution * monthly_orders
    net_profit = monthly_contribution - monthly_fixed

    if contribution > 0:
        break_even = min(monthly_fixed / (contribution * DAYS_PER_MONTH), BREAK_EVEN_CAP_ORDERS)
    else:
        break_even = BREAK_EVEN_CAP_ORDERS
    break_even_revenue = min(break_even * price * DAYS_PER_MONTH, 1e12)
    if daily > 0 and break_even < BREAK_EVEN_CAP_ORDERS:
        margin_of_safety = (daily - break_even) / daily
    else:
        margin_of_safety = 0.0

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(investment / net_profit, PAYBACK_CAP_MONTHS)
    else:
        payback = PAYBACK_CAP_MONTHS

    category_contributions = {
        str(name): contribution * float(ratio) for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "gross_profit_per_order": unit["gross_profit"],
        "variable_cost_per_order": unit["variable_cost"],
        "ingredient_cost_per_order": unit["ingredient_cost"],
        "packaging_cost_per_order": unit["packaging_cost"],
        "commission_cost_per_order": unit["commission_cost"],
        "platform_fee_cost_per_order": unit["platform_fee_cost"],
        "delivery_subsidy_per_order": unit["delivery_subsidy"],
        "ingredient_discount_rate": unit["ingredient_discount_rate"],
        "contribution_per_order": contribution,
        "contribution_margin": contribution / price if price > 0 else 0.0,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": unit["variable_cost"] * monthly_orders,
        "monthly_platform_costs": (unit["commission_cost"] + unit["platform_fee_cost"]) * monthly_orders,
        "monthly_gross_profit": unit["gross_profit"] * monthly_orders,
        "monthly_contribution": monthly_contribution,
        "monthly_fixed_costs": monthly_fixed,
        "fixed_cost_breakdown": fixed_breakdown,
        "break_even_daily_orders": break_even,
        "break_even_monthly_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "category_contributions": category_contributions,
        "initial_investment": investment,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _sensitivity_ranking(project: Project, base_profit: float) -> List[Tuple[str, float]]:
    ranking: List[Tuple[str, float]] = []
    for name in SENSITIVITY_FACTORS:
        value = float(getattr(project, name))
        profit_up = _net_profit_for(replace(project, **{name: value * (1.0 + SENSITIVITY_SHIFT)}))
        profit_down = _net_profit_for(replace(project, **{name: value * (1.0 - SENSITIVITY_SHIFT)}))
        swing = abs(profit_up - profit_down)
        impact = swing / abs(base_profit) if abs(base_profit) > 1e-9 else swing
        ranking.append((name, float(round(impact, 6))))
    ranking.sort(key=lambda item: item[1], reverse=True)
    return ranking


def _build_suggestions(
    project: Project, results: Mapping[str, Any], ranking: List[Tuple[str, float]]
) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results["monthly_revenue"])
    if revenue > 0:
        gross_margin = float(results["gross_profit_margin"])
        if gross_margin < 0.62:
            suggestions.append(
                f"Ingredient and packaging costs absorb {1 - gross_margin:.1%} of the unit price; "
                "renegotiate supplier prices and tighten portion control to lift gross margin above 62%."
            )
        rent_ratio = float(project.monthly_rent) / revenue
        if rent_ratio > 0.12:
            suggestions.append(
                f"Rent equals {rent_ratio:.1%} of monthly revenue (benchmark about 12%); "
                "consider renegotiating the lease or relocating to a lower-cost frontage."
            )
        labor_ratio = float(project.monthly_labor_cost) / revenue
        if labor_ratio > 0.25:
            suggestions.append(
                f"Labor equals {labor_ratio:.1%} of monthly revenue (benchmark about 25%); "
                "adjust shift scheduling to demand peaks and cross-train staff."
            )
        platform_ratio = float(results["monthly_platform_costs"]) / revenue
        if platform_ratio > 0.22:
            suggestions.append(
                f"Commission and platform fees equal {platform_ratio:.1%} of revenue; "
                "grow direct-to-consumer channels to reduce platform dependence."
            )
        marketing_ratio = float(project.monthly_marketing_cost) / revenue
        if marketing_ratio > 0.08:
            suggestions.append(
                f"Marketing equals {marketing_ratio:.1%} of revenue; focus spend on the highest-converting channels."
            )
    if float(results["predicted_daily_orders"]) < float(results["break_even_daily_orders"]):
        suggestions.append(
            "Predicted daily orders are below the break-even volume; prioritise traffic growth "
            "and conversion improvements before adding fixed costs."
        )
    payback = float(results["payback_period_months"])
    if payback >= PAYBACK_CAP_MONTHS or payback > 24:
        suggestions.append(
            "Payback exceeds 24 months; review the initial investment scope or phase equipment purchases."
        )
    if ranking:
        suggestions.append(
            f"Profit is most sensitive to '{ranking[0][0]}'; place this factor at the top of the monthly review."
        )
    for filler in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if filler not in suggestions:
            suggestions.append(filler)
    return suggestions[:5]


def perform_sensitivity_analysis(
    project: Project, analysis_results: Mapping[str, Any]
) -> Dict[str, Any]:
    """Rank profit drivers by impact and generate 3-5 optimisation suggestions."""
    base_profit = float(analysis_results["net_profit"])
    ranking = _sensitivity_ranking(project, base_profit)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
