"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace

from ..core.constants import (
    CATEGORY_PRICE_INDEX,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_TIERS,
    DEPRECIATION_MONTHS,
    GROSS_MARGIN_BENCHMARK_PCT,
    INDUSTRY_BENCHMARKS,
    INGREDIENT_BULK_TIERS,
    PAYBACK_NEVER_MONTHS,
    PAYBACK_TARGET_MONTHS,
    SENSITIVITY_SHOCK,
)
from ..core.project_models import Project
from .prediction_engine import effective_unit_price, predict_daily_orders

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
    "category_influence_factor",
)

FACTOR_LABELS = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customer flow",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "platform_subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}


def _tier_adjustment(daily_orders: float, tiers) -> float:
    """Return the adjustment of the highest tier reached by ``daily_orders``."""
    for threshold, adjustment in sorted(tiers, key=lambda tier: tier[0], reverse=True):
        if daily_orders >= threshold:
            return adjustment
    return 0.0


def _evaluate(project: Project) -> dict:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly profitability KPIs for a project.

    Keys returned (all numeric, never None):
        predicted_daily_orders, avg_item_price (customer unit price after subsidy),
        gross_profit_margin (percent), net_profit (monthly, currency),
        payback_period_months (999.0 when the store never pays back),
        plus supporting values used by reports: monthly_revenue,
        monthly_variable_costs, monthly_fixed_costs, contribution_per_order,
        break_even_daily_orders (inf when unreachable), margin_of_safety,
        ingredient_discount, platform_fee_relief, effective_ingredient_ratio,
        effective_platform_fee_rate, category_contribution.
    """
    daily_orders = max(0.0, float(prediction_results["daily_orders"]))
    unit_price = float(
        prediction_results.get("effective_unit_price", effective_unit_price(project))
    )

    # Tiered cost structures
    ingredient_discount = _tier_adjustment(daily_orders, INGREDIENT_BULK_TIERS)
    fee_relief = _tier_adjustment(daily_orders, DELIVERY_SUBSIDY_TIERS)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_fee = max(0.0, project.platform_fee_rate - fee_relief)
    packaging_ratio = project.packaging_cost_ratio
    commission = project.commission_rate

    # Variable vs fixed cost structure (per order variable, monthly fixed)
    variable_ratio = ingredient_ratio + packaging_ratio + commission + platform_fee
    unit_variable_cost = unit_price * variable_ratio
    contribution_per_order = unit_price - unit_variable_cost

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price
    monthly_variable_costs = monthly_orders * unit_variable_cost
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed_costs = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + depreciation
    )

    net_profit = monthly_orders * contribution_per_order - monthly_fixed_costs

    gross_profit_margin = (1.0 - ingredient_ratio - packaging_ratio) * 100.0 if unit_price > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(project.initial_investment / net_profit, PAYBACK_NEVER_MONTHS)
    else:
        payback = PAYBACK_NEVER_MONTHS

    if contribution_per_order > 0:
        break_even = monthly_fixed_costs / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even = float("inf")

    if daily_orders > 0 and math.isfinite(break_even):
        margin_of_safety = (daily_orders - break_even) / daily_orders
    else:
        margin_of_safety = 0.0

    category_contribution = {}
    for name in project.categories:
        index = CATEGORY_PRICE_INDEX.get(str(name).strip().lower(), 1.0)
        category_price = unit_price * index
        category_contribution[name] = category_price * (1.0 - variable_ratio)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_costs": monthly_variable_costs,
        "monthly_fixed_costs": monthly_fixed_costs,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even,
        "margin_of_safety": margin_of_safety,
        "ingredient_discount": ingredient_discount,
        "platform_fee_relief": fee_relief,
        "effective_ingredient_ratio": ingredient_ratio,
        "effective_platform_fee_rate": platform_fee,
        "category_contribution": category_contribution,
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and generate suggestions.

    ``sensitivity_analysis`` holds (factor name, impact) pairs, where impact is the
    change in monthly net profit caused by a +10% change of the factor, sorted by
    absolute impact (largest first).  ``suggestions`` is a list of advice strings.
    """
    base = _evaluate(project)
    base_profit = base["net_profit"]

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        up_project = replace(project, **{factor: original * (1.0 + SENSITIVITY_SHOCK)})
        down_project = replace(project, **{factor: original * (1.0 - SENSITIVITY_SHOCK)})
        up_delta = _evaluate(up_project)["net_profit"] - base_profit
        down_delta = _evaluate(down_project)["net_profit"] - base_profit
        impact = (up_delta - down_delta) / 2.0
        impacts.append((factor, float(impact)))
    impacts.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, base, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project: Project, results: dict, impacts: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    net_profit = results["net_profit"]
    payback = results["payback_period_months"]
    break_even = results["break_even_daily_orders"]
    daily = results["predicted_daily_orders"]

    if net_profit < 0:
        suggestions.append(
            "Monthly net profit is negative: raise daily order volume or reduce fixed costs "
            "(rent, labor, marketing)."
        )
    else:
        suggestions.append(f"Monthly net profit is positive ({net_profit:,.0f}); keep monitoring cost ratios.")

    if payback >= PAYBACK_NEVER_MONTHS:
        suggestions.append("The store never pays back under current assumptions; the project is not feasible as configured.")
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target; "
            "consider reducing the initial investment."
        )

    if math.isfinite(break_even):
        if daily < break_even:
            suggestions.append(
                f"Predicted daily orders ({daily:.1f}) are below the break-even level ({break_even:.1f}); "
                "improve exposure or conversion."
            )
        elif results["margin_of_safety"] < 0.1:
            suggestions.append(
                f"Margin of safety is only {results['margin_of_safety']:.1%}; order volumes have little buffer."
            )
    else:
        suggestions.append("Contribution per order is not positive; the break-even point cannot be reached.")

    if results["gross_profit_margin"] < GROSS_MARGIN_BENCHMARK_PCT:
        suggestions.append(
            f"Gross profit margin ({results['gross_profit_margin']:.1f}%) is below the "
            f"{GROSS_MARGIN_BENCHMARK_PCT:.0f}% benchmark; review ingredient and packaging costs."
        )

    benchmark_values = {
        "ingredient_cost_ratio": results["effective_ingredient_ratio"],
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": results["effective_platform_fee_rate"],
        "conversion_rate": project.conversion_rate,
    }
    for field_name, (low, high, description) in INDUSTRY_BENCHMARKS.items():
        value = benchmark_values[field_name]
        if not low <= value <= high:
            suggestions.append(
                f"{description.capitalize()} of {value:.1%} is outside the industry range "
                f"({low:.0%}-{high:.0%})."
            )

    for factor, impact in impacts[:3]:
        label = FACTOR_LABELS.get(factor, factor)
        direction = "increases" if impact >= 0 else "decreases"
        suggestions.append(
            f"{label} is a key driver: a 10% rise {direction} monthly net profit by {abs(impact):,.0f}."
        )

    return suggestions
