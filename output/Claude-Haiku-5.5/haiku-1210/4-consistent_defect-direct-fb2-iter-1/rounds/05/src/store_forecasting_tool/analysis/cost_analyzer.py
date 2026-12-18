"""Cost structure, contribution margin, break-even and sensitivity analysis."""
from __future__ import annotations

from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0          # sentinel: store never pays back
UNREACHABLE_BREAK_EVEN = 999999.0     # sentinel: break-even not reachable
PAYBACK_BENCHMARK_MONTHS = 24.0
GROSS_MARGIN_BENCHMARK = 60.0
RENT_RATIO_BENCHMARK = 0.15
LABOR_RATIO_BENCHMARK = 0.30
COMMISSION_BENCHMARK = 0.20
SCENARIO_MULTIPLIERS = (0.5, 0.75, 1.0, 1.25, 1.5)
SENSITIVITY_SHIFT = 0.10
# (daily order threshold, ingredient discount) and (daily order threshold, delivery subsidy CNY per order)
INGREDIENT_BULK_TIERS = ((0, 0.0), (150, 0.03), (300, 0.06))
DELIVERY_SUBSIDY_TIERS = ((0, 0.0), (200, 1.0), (400, 2.0))
SENSITIVITY_FACTORS = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence",
)


def _tier_value(volume: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    value = tiers[0][1]
    for threshold, tier_value in tiers:
        if volume >= threshold:
            value = tier_value
    return value


def _normalized_categories(categories: Dict[str, float]) -> Dict[str, float]:
    positive = {name: value for name, value in categories.items() if value > 0}
    total = sum(positive.values())
    if total <= 0:
        return {}
    return {name: value / total for name, value in positive.items()}


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute monthly economics for the store.

    Keys always hold finite numbers (sentinel values are used when a store
    never pays back or break-even is unreachable).
    """
    orders = max(float(prediction_results["predicted_daily_orders"]), 0.0)
    price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)

    ingredient_discount = _tier_value(orders, INGREDIENT_BULK_TIERS)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    delivery_subsidy = _tier_value(orders, DELIVERY_SUBSIDY_TIERS)

    variable_ratio = (
        ingredient_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    cogs_ratio = ingredient_ratio + project.packaging_cost_ratio
    variable_cost_per_order = price * variable_ratio + delivery_subsidy
    contribution_per_order = price - variable_cost_per_order

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    monthly_variable_cost = monthly_orders * variable_cost_per_order
    depreciation_monthly = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs_monthly = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation_monthly
    )
    net_profit = monthly_revenue - monthly_variable_cost - fixed_costs_monthly
    gross_profit = monthly_revenue - monthly_orders * price * cogs_ratio
    gross_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(project.initial_investment / net_profit, NEVER_PAYBACK_MONTHS)
    else:
        payback = NEVER_PAYBACK_MONTHS

    if contribution_per_order > 0:
        break_even_orders = min(
            fixed_costs_monthly / (contribution_per_order * DAYS_PER_MONTH),
            UNREACHABLE_BREAK_EVEN,
        )
    else:
        break_even_orders = UNREACHABLE_BREAK_EVEN

    category_contribution: Dict[str, float] = {}
    for name, share in _normalized_categories(project.categories).items():
        unit = price * share * (1.0 - variable_ratio) - delivery_subsidy * share
        category_contribution[name] = round(unit, 2)

    scenarios: List[Tuple[float, float]] = []
    for multiplier in SCENARIO_MULTIPLIERS:
        scenario_orders = orders * multiplier
        scenario_profit = (
            scenario_orders * DAYS_PER_MONTH * contribution_per_order - fixed_costs_monthly
        )
        scenarios.append((round(scenario_orders, 2), round(scenario_profit, 2)))

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(gross_margin, 2),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_variable_cost": round(monthly_variable_cost, 2),
        "fixed_costs_monthly": round(fixed_costs_monthly, 2),
        "depreciation_monthly": round(depreciation_monthly, 2),
        "variable_cost_per_order": round(variable_cost_per_order, 2),
        "contribution_per_order": round(contribution_per_order, 2),
        "ingredient_discount": ingredient_discount,
        "delivery_subsidy_per_order": delivery_subsidy,
        "break_even_daily_orders": round(break_even_orders, 2),
        "break_even_scenarios": scenarios,
        "category_contribution": category_contribution,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _factor_impacts(project: Project) -> List[Tuple[str, float]]:
    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base = float(getattr(project, factor))
        if base == 0:
            impacts.append((factor, 0.0))
            continue
        low_project = replace(project, **{factor: base * (1.0 - SENSITIVITY_SHIFT)})
        high_project = replace(project, **{factor: base * (1.0 + SENSITIVITY_SHIFT)})
        swing = abs(_net_profit_for(high_project) - _net_profit_for(low_project))
        impacts.append((factor, round(swing, 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)
    return impacts


def _build_suggestions(project: Project, results: Dict[str, Any], impacts: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin is {gross_margin:.1f}%, below the {GROSS_MARGIN_BENCHMARK:.0f}% "
            "benchmark: renegotiate ingredient purchasing and tighten portion control."
        )
    if project.ingredient_cost_ratio > 0.35:
        suggestions.append(
            f"Ingredient cost ratio of {project.ingredient_cost_ratio:.0%} is high: review the "
            "recipe cost card, substitute expensive ingredients and use bulk-purchase tiers."
        )
    delivery_share = project.commission_rate + project.platform_fee_rate
    if delivery_share > COMMISSION_BENCHMARK:
        suggestions.append(
            f"Platform commission and fees total {delivery_share:.0%} of price: push private-domain "
            "ordering and membership to shift orders to self-owned channels."
        )
    revenue = float(results["monthly_revenue"])
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            suggestions.append(
                f"Rent equals {rent_ratio:.0%} of revenue (benchmark <= {RENT_RATIO_BENCHMARK:.0%}): "
                "negotiate rent or look for higher-traffic sites."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            suggestions.append(
                f"Labour cost equals {labor_ratio:.0%} of revenue: align staffing with the "
                "weekday/weekend demand curve to reduce idle hours."
            )
    payback = float(results["payback_period_months"])
    if payback >= NEVER_PAYBACK_MONTHS or payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            "Payback period exceeds the 24-month target: reduce initial investment or raise "
            "order volume through promotions and delivery coverage."
        )
    if float(results["predicted_daily_orders"]) < float(results["break_even_daily_orders"]):
        suggestions.append(
            f"Predicted orders ({results['predicted_daily_orders']:.1f}/day) are below break-even "
            f"({results['break_even_daily_orders']:.1f}/day): focus on exposure and conversion."
        )
    if impacts and impacts[0][1] > 0:
        suggestions.append(
            f"Net profit is most sensitive to '{impacts[0][0]}': monitor it weekly and manage it first."
        )
    fillers = [
        "Introduce bundle meals and combo promotions to raise average item price.",
        "Optimise the category mix toward categories with higher unit contribution.",
        "Build a membership programme to raise repeat conversion rate.",
        "Track the weekday, weekend and holiday demand curves to plan inventory and promotions.",
    ]
    for filler in fillers:
        if len(suggestions) >= 3:
            break
        suggestions.append(filler)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by impact on net profit and generate improvement suggestions.

    ``sensitivity_analysis`` contains (factor name, swing) pairs, where the swing is the
    absolute change in monthly net profit when the factor moves by +/-10%, sorted by impact.
    """
    impacts = _factor_impacts(project)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
