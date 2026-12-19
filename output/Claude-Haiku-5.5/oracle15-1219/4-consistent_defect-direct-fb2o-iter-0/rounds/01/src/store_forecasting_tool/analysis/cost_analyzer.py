"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace

from ..core.project_models import Project
from .prediction_engine import (
    customer_unit_price,
    normalized_categories,
    predict_daily_orders,
)

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
BULK_PURCHASE_TIERS = ((150.0, 0.93), (100.0, 0.97))  # (min daily orders, ingredient cost multiplier)
DELIVERY_SUBSIDY_THRESHOLD = 100.0
DELIVERY_SUBSIDY_PER_ORDER = 1.0
GROSS_MARGIN_BENCHMARK = 0.60
PAYBACK_TARGET_MONTHS = 24.0
SAFETY_MARGIN_TARGET = 0.20
SENSITIVITY_STEP = 0.10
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
)


def ingredient_tier_multiplier(daily_orders: float) -> float:
    """Ingredient cost multiplier granted by bulk purchasing tiers."""
    for threshold, multiplier in BULK_PURCHASE_TIERS:
        if daily_orders >= threshold:
            return multiplier
    return 1.0


def compute_economics(project: Project, daily_orders: float) -> dict:
    """Compute monthly economics for a given average daily order volume."""
    price = customer_unit_price(project)
    daily = max(float(daily_orders), 0.0)
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * price

    tier = ingredient_tier_multiplier(daily)
    ingredient = revenue * float(project.ingredient_cost_ratio) * tier
    packaging = revenue * float(project.packaging_cost_ratio)
    commission = revenue * float(project.commission_rate)
    platform_fee = revenue * float(project.platform_fee_rate)
    variable_total = ingredient + packaging + commission + platform_fee

    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_total = rent + labor + marketing + depreciation

    delivery_subsidy = (
        monthly_orders * DELIVERY_SUBSIDY_PER_ORDER
        if daily >= DELIVERY_SUBSIDY_THRESHOLD
        else 0.0
    )

    gross_profit = revenue - ingredient - packaging
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_total - fixed_total + delivery_subsidy

    contribution_per_order = price * (
        1.0
        - float(project.ingredient_cost_ratio)
        - float(project.packaging_cost_ratio)
        - float(project.commission_rate)
        - float(project.platform_fee_rate)
    )
    if contribution_per_order > 0:
        break_even = fixed_total / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even = math.inf

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = math.inf

    return {
        "customer_unit_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_multiplier": tier,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform_fee,
        "variable_total": variable_total,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_total": fixed_total,
        "delivery_subsidy_income": delivery_subsidy,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even,
        "payback_period_months": payback,
    }


def monthly_net_profit_at(project: Project, daily_orders: float) -> float:
    """Monthly net profit at a given average daily order volume."""
    return compute_economics(project, daily_orders)["net_profit"]


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure, profitability and payback for the predicted order volume."""
    daily = float(prediction_results["predicted_daily_orders"])
    econ = compute_economics(project, daily)

    shares = normalized_categories(project.categories)
    category_contribution = {}
    for name, share in shares.items():
        monthly_units = daily * DAYS_PER_MONTH * share
        category_contribution[name] = {
            "share": share,
            "unit_contribution": econ["contribution_per_order"],
            "monthly_contribution": monthly_units * econ["contribution_per_order"],
        }

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": econ["customer_unit_price"],
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": econ["payback_period_months"],
        "orders_low": float(prediction_results.get("orders_low", daily)),
        "orders_high": float(prediction_results.get("orders_high", daily)),
        "monthly_revenue": econ["monthly_revenue"],
        "gross_profit": econ["gross_profit"],
        "monthly_variable_costs": econ["variable_total"],
        "monthly_fixed_costs": econ["fixed_total"],
        "delivery_subsidy_income": econ["delivery_subsidy_income"],
        "contribution_per_order": econ["contribution_per_order"],
        "break_even_daily_orders": econ["break_even_daily_orders"],
        "fixed_costs": {
            "rent": econ["rent"],
            "labor": econ["labor"],
            "marketing": econ["marketing"],
            "depreciation": econ["depreciation"],
        },
        "variable_costs": {
            "ingredient": econ["ingredient"],
            "packaging": econ["packaging"],
            "commission": econ["commission"],
            "platform_fee": econ["platform_fee"],
        },
        "ingredient_tier_multiplier": econ["ingredient_multiplier"],
        "category_contribution": category_contribution,
        "fluctuation_curves": dict(prediction_results.get("fluctuation_curves", {})),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def _build_suggestions(project: Project, econ: dict, daily: float, ranking: list) -> list[str]:
    candidates: list[str] = []

    top_factor, top_swing = ranking[0]
    candidates.append(
        f"Most sensitive driver is '{top_factor}': a {SENSITIVITY_STEP:.0%} change moves "
        f"monthly net profit by {top_swing:,.0f}; prioritise it in operating reviews."
    )

    revenue = econ["monthly_revenue"]
    if revenue > 0:
        margin = econ["gross_profit_margin"]
        if margin < GROSS_MARGIN_BENCHMARK:
            candidates.append(
                f"Gross profit margin is {margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} "
                "benchmark: renegotiate ingredient and packaging suppliers and tighten portioning."
            )
        if float(project.ingredient_cost_ratio) > 0.35:
            candidates.append(
                f"Ingredient cost ratio is {float(project.ingredient_cost_ratio):.1%}: consolidate "
                "purchasing to reach the bulk-purchase tiers and reduce waste."
            )
        rent_ratio = float(project.monthly_rent) / revenue
        if rent_ratio > 0.12:
            candidates.append(
                f"Rent takes {rent_ratio:.1%} of revenue: renegotiate the lease or evaluate a "
                "relocation to a lower-cost location."
            )
        labor_ratio = float(project.monthly_labor_cost) / revenue
        if labor_ratio > 0.25:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue: adjust shift scheduling to demand "
                "peaks and cross-train core staff."
            )
        channel_ratio = float(project.commission_rate) + float(project.platform_fee_rate)
        if channel_ratio > 0.25:
            candidates.append(
                f"Platform commission and fees total {channel_ratio:.1%}: grow direct-ordering "
                "channels to reduce delivery-platform dependence."
            )

    if float(project.conversion_rate) < 0.30:
        candidates.append(
            f"In-store conversion rate is {float(project.conversion_rate):.1%}: improve menu "
            "presentation, featured bundles and in-store promotions."
        )

    break_even = econ["break_even_daily_orders"]
    if not math.isfinite(break_even) or daily < break_even * (1 + SAFETY_MARGIN_TARGET):
        candidates.append(
            "Safety margin over break-even is thin: focus marketing spend on raising daily "
            "order volume above the break-even level."
        )

    payback = econ["payback_period_months"]
    if not math.isfinite(payback) or payback > PAYBACK_TARGET_MONTHS:
        candidates.append(
            f"Payback period exceeds {PAYBACK_TARGET_MONTHS:.0f} months: consider reducing the "
            "initial investment or fixed costs before opening."
        )

    generic = [
        "Track daily orders against the break-even volume every week and act on early deviations.",
        "Use off-peak weekday promotions to smooth the weekday/weekend order fluctuation.",
        "Review the category mix regularly to keep the category influence factor at or above 1.0.",
    ]

    final = candidates[:5]
    for text in generic:
        if len(final) >= 3:
            break
        if text not in final:
            final.append(text)
    return final[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank input factors by their impact on monthly net profit and generate suggestions.

    Each factor is perturbed by -/+10%; the swing in monthly net profit is the impact.
    """
    daily = float(analysis_results.get("predicted_daily_orders", predict_daily_orders(project)["predicted_daily_orders"]))
    econ = compute_economics(project, daily)

    ranking: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base = float(getattr(project, factor))
        low_project = replace(project, **{factor: base * (1 - SENSITIVITY_STEP)})
        high_project = replace(project, **{factor: base * (1 + SENSITIVITY_STEP)})
        swing = abs(_net_profit_for(high_project) - _net_profit_for(low_project))
        ranking.append((factor, float(swing)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, econ, daily, ranking)
    return {"sensitivity_analysis": ranking, "suggestions": suggestions}
