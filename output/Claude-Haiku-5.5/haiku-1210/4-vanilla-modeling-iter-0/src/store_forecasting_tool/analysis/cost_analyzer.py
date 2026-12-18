"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import fields

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_PERIOD_MONTHS = 60
SENSITIVITY_STEP = 0.10
PAYBACK_BENCHMARK_MONTHS = 36.0

# Tiered cost rules: (monthly order threshold, ingredient discount rate), highest tier first.
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = ((6000.0, 0.06), (3000.0, 0.03))
# Delivery subsidy: (monthly order threshold, commission rate reduction).
DELIVERY_SUBSIDY_TIER: tuple[float, float] = (4000.0, 0.02)

SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("daily_customers", "Daily customer traffic"),
    ("conversion_rate", "In-store conversion rate"),
    ("avg_item_price", "Average item price"),
    ("subsidy_rate", "Platform subsidy rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)


def _ingredient_discount(monthly_orders: float) -> float:
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if monthly_orders >= threshold:
            return rate
    return 0.0


def _commission_reduction(monthly_orders: float) -> float:
    threshold, reduction = DELIVERY_SUBSIDY_TIER
    return reduction if monthly_orders >= threshold else 0.0


def _economics(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Compute monthly economics for a given daily order volume and unit price."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    ingredient_discount = _ingredient_discount(monthly_orders)
    commission_reduction = _commission_reduction(monthly_orders)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    commission = max(0.0, project.commission_rate - commission_reduction)
    packaging = project.packaging_cost_ratio
    platform_fee = project.platform_fee_rate

    unit_variable_cost = unit_price * (ingredient_ratio + packaging + commission + platform_fee)
    contribution_per_order = unit_price - unit_variable_cost
    contribution_margin_ratio = contribution_per_order / unit_price if unit_price > 0 else 0.0

    monthly_revenue = monthly_orders * unit_price
    monthly_variable_cost = monthly_orders * unit_variable_cost
    monthly_gross_profit = monthly_revenue - monthly_variable_cost
    gross_profit_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    monthly_depreciation = project.initial_investment / DEPRECIATION_PERIOD_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": monthly_depreciation,
    }
    monthly_fixed_cost = sum(fixed_costs.values())

    net_profit = monthly_gross_profit - monthly_fixed_cost

    if project.initial_investment <= 0:
        payback_months = 0.0
    elif net_profit > 0:
        payback_months = project.initial_investment / net_profit
    else:
        payback_months = float("inf")

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed_cost / (contribution_per_order * DAYS_PER_MONTH)
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * unit_price
    else:
        break_even_daily = float("inf")
        break_even_revenue = float("inf")

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_fixed_cost": monthly_fixed_cost,
        "fixed_cost_breakdown": fixed_costs,
        "monthly_depreciation": monthly_depreciation,
        "unit_variable_cost": unit_variable_cost,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue": break_even_revenue,
        "ingredient_discount_rate": ingredient_discount,
        "commission_reduction": commission_reduction,
        "delivery_subsidy_applied": commission_reduction > 0,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs, margins, profit and payback for the forecast volume.

    Returns keys including: predicted_daily_orders, avg_item_price, gross_profit_margin,
    net_profit (monthly), payback_period_months (float('inf') when the store never pays back).
    """
    daily_orders = float(prediction_results["average_daily_orders"])
    unit_price = float(
        prediction_results.get(
            "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)
        )
    )
    result = _economics(project, daily_orders, unit_price)
    result["predicted_daily_orders"] = daily_orders
    result["avg_item_price"] = unit_price
    return result


def _full_result(project: Project) -> dict:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on net profit and build improvement suggestions.

    sensitivity_analysis: list of (factor label, impact degree) sorted descending.
    The impact degree is the relative change in net profit caused by a +10% change in the factor.
    """
    merged = dict(_full_result(project))
    merged.update(analysis_results)
    base_profit = float(merged["net_profit"])

    impacts: list[tuple[str, float]] = []
    for field_name, label in SENSITIVITY_FACTORS:
        value = float(getattr(project, field_name))
        changed = project.copy_with(**{field_name: value * (1.0 + SENSITIVITY_STEP)})
        new_profit = float(_full_result(changed)["net_profit"])
        impact = abs(new_profit - base_profit) / max(abs(base_profit), 1.0)
        impacts.append((label, float(impact)))
    impacts.sort(key=lambda pair: pair[1], reverse=True)

    suggestions = _build_suggestions(project, merged, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project: Project, res: dict, impacts: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    revenue = float(res.get("monthly_revenue", 0.0))
    payback = float(res.get("payback_period_months", float("inf")))

    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        platform_ratio = project.commission_rate + project.platform_fee_rate
        if rent_ratio > 0.15:
            suggestions.append(
                f"Rent equals {rent_ratio:.1%} of revenue (benchmark 15% or less): renegotiate the lease "
                "or consider a lower-cost location."
            )
        if labor_ratio > 0.25:
            suggestions.append(
                f"Core labor equals {labor_ratio:.1%} of revenue (benchmark 25% or less): optimize shift "
                "scheduling aligned with the weekday/weekend/holiday demand curves."
            )
        if platform_ratio > 0.20:
            suggestions.append(
                f"Commission and platform fees total {platform_ratio:.1%}: negotiate lower rates or grow "
                "direct-channel orders to reduce channel costs."
            )
    if float(res.get("gross_profit_margin", 0.0)) < 0.60:
        suggestions.append(
            "Gross profit margin is below 60%: negotiate bulk ingredient purchasing and tighten portion control."
        )
    if not math.isfinite(payback) or payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            "Payback exceeds 36 months: raise daily traffic through targeted marketing or improve "
            "in-store conversion through menu and category optimization."
        )
    if impacts:
        suggestions.append(
            f"Most sensitive factor is '{impacts[0][0]}': set up weekly monitoring and control plans for it."
        )

    generic = [
        "Tune the platform subsidy rate to balance customer price against order volume.",
        "Optimize the category mix to raise the category match score and in-store conversion.",
        "Track weekday, weekend and holiday demand curves to plan inventory and staffing.",
        "Review marketing spend against order growth each month.",
    ]
    for text in generic:
        if len(suggestions) >= 3:
            break
        if text not in suggestions:
            suggestions.append(text)

    unique: list[str] = []
    for text in suggestions:
        if text not in unique:
            unique.append(text)
    return unique[:5]
