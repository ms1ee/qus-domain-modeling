"""Cost structure, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any

from ..core.project_models import PARAMETER_ORDER, CostTier, Project, get_benchmark
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 999.0
SENSITIVITY_STEP = 0.10
SCENARIO_MULTIPLIERS = (0.50, 0.75, 1.00, 1.25, 1.50)

# Tiered cost structures keyed on monthly order volume.
INGREDIENT_COST_TIERS: tuple[CostTier, ...] = (
    CostTier(thresholdQuantity=9000.0, discountRate=0.03),
    CostTier(thresholdQuantity=15000.0, discountRate=0.06),
    CostTier(thresholdQuantity=24000.0, discountRate=0.10),
)
DELIVERY_SUBSIDY_TIERS: tuple[CostTier, ...] = (
    CostTier(thresholdQuantity=6000.0, discountRate=0.01),
    CostTier(thresholdQuantity=12000.0, discountRate=0.02),
)


def _tier_rate(quantity: float, tiers: tuple[CostTier, ...]) -> float:
    rate = 0.0
    for tier in sorted(tiers, key=lambda t: t.thresholdQuantity):
        if quantity >= tier.thresholdQuantity:
            rate = tier.discountRate
    return rate


def _evaluate(project: Project, daily_orders: float, price: float) -> dict[str, float]:
    """Monthly financials for a given daily order volume and customer unit price."""
    daily = max(0.0, float(daily_orders))
    monthly_orders = daily * DAYS_PER_MONTH

    ingredient_discount = _tier_rate(monthly_orders, INGREDIENT_COST_TIERS)
    delivery_reduction = _tier_rate(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = max(
        0.0, project.commission_rate + project.platform_fee_rate - delivery_reduction
    )

    cogs_per_order = price * (ingredient_ratio + packaging_ratio)
    selling_per_order = price * commission_ratio
    contribution_per_order = price - cogs_per_order - selling_per_order

    monthly_revenue = monthly_orders * price
    monthly_cogs = monthly_orders * cogs_per_order
    monthly_gross_profit = monthly_revenue - monthly_cogs
    monthly_selling = monthly_orders * selling_per_order

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_monthly = (
        project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost + depreciation
    )
    net_profit = monthly_gross_profit - monthly_selling - fixed_monthly

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_cogs": monthly_cogs,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_selling_costs": monthly_selling,
        "depreciation_monthly": depreciation,
        "fixed_monthly_costs": fixed_monthly,
        "net_profit": net_profit,
        "gross_profit_margin": 1.0 - (ingredient_ratio + packaging_ratio),
        "variable_cost_per_order": cogs_per_order + selling_per_order,
        "contribution_per_order": contribution_per_order,
        "ingredient_discount_rate": ingredient_discount,
        "delivery_reduction_rate": delivery_reduction,
    }


def _payback_months(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return MAX_PAYBACK_MONTHS
    return min(initial_investment / net_profit, MAX_PAYBACK_MONTHS)


def _break_even(evaluation: dict[str, float], price: float) -> tuple[float, float]:
    contribution = evaluation["contribution_per_order"]
    if contribution <= 0:
        return math.inf, math.inf
    monthly_orders = evaluation["fixed_monthly_costs"] / contribution
    return monthly_orders / DAYS_PER_MONTH, monthly_orders * price


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Classify costs, compute profitability, payback and break-even for a forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["effective_unit_price"])
    ev = _evaluate(project, daily_orders, price)

    payback = _payback_months(project.initial_investment, ev["net_profit"])
    be_daily, be_revenue = _break_even(ev, price)

    scenarios = []
    for multiplier in SCENARIO_MULTIPLIERS:
        scenario_daily = daily_orders * multiplier
        s_ev = _evaluate(project, scenario_daily, price)
        scenarios.append(
            {
                "order_volume": scenario_daily,
                "total_revenue": s_ev["monthly_revenue"],
                "total_cost": s_ev["monthly_revenue"] - s_ev["net_profit"],
            }
        )

    revenue = ev["monthly_revenue"]
    cost_breakdown = {
        "ingredients_and_packaging": ev["monthly_cogs"],
        "commissions_and_platform_fees": ev["monthly_selling_costs"],
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": ev["depreciation_monthly"],
        "fixed_total": ev["fixed_monthly_costs"],
        "revenue": revenue,
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "base_unit_price": float(prediction_results.get("base_unit_price", project.avg_item_price)),
        "gross_profit_margin": ev["gross_profit_margin"],
        "net_profit": ev["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": ev["monthly_gross_profit"],
        "monthly_selling_costs": ev["monthly_selling_costs"],
        "fixed_monthly_costs": ev["fixed_monthly_costs"],
        "variable_cost_per_order": ev["variable_cost_per_order"],
        "contribution_per_order": ev["contribution_per_order"],
        "ingredient_discount_rate": ev["ingredient_discount_rate"],
        "delivery_reduction_rate": ev["delivery_reduction_rate"],
        "break_even_daily_orders": be_daily,
        "break_even_monthly_revenue": be_revenue,
        "break_even_scenarios": scenarios,
        "cost_breakdown": cost_breakdown,
        "forecast_details": dict(prediction_results),
    }


def _build_suggestions(
    project: Project,
    results: dict[str, Any],
    impacts: list[tuple[str, float]],
) -> list[str]:
    """Return between 3 and 5 data-driven improvement suggestions."""
    candidates: list[tuple[str, str]] = []
    revenue = float(results["monthly_revenue"])
    breakdown = results["cost_breakdown"]
    margin = float(results["gross_profit_margin"])
    margin_bench = get_benchmark("gross_profit_margin")

    if margin < margin_bench:
        candidates.append((
            "Cost structure",
            f"Gross profit margin is {margin:.1%}, below the {margin_bench:.0%} benchmark. "
            "Tighten portion control and renegotiate ingredient and packaging contracts.",
        ))
    if project.ingredient_cost_ratio > get_benchmark("ingredient_cost_ratio"):
        candidates.append((
            "Procurement",
            f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%}. Consolidate purchasing "
            "to reach the bulk-purchase discount tiers (monthly order thresholds).",
        ))
    if revenue > 0:
        rent_ratio = breakdown["rent"] / revenue
        labor_ratio = breakdown["labor"] / revenue
        if rent_ratio > get_benchmark("rent_cost_ratio"):
            candidates.append((
                "Rent",
                f"Rent takes {rent_ratio:.1%} of revenue against a {get_benchmark('rent_cost_ratio'):.0%} "
                "benchmark. Negotiate rent steps or consider a smaller unit.",
            ))
        if labor_ratio > get_benchmark("labor_cost_ratio"):
            candidates.append((
                "Staffing",
                f"Labour takes {labor_ratio:.1%} of revenue against a {get_benchmark('labor_cost_ratio'):.0%} "
                "benchmark. Align staffing rosters with the weekday, weekend and holiday volume curves.",
            ))
    if project.conversion_rate < get_benchmark("conversion_rate"):
        candidates.append((
            "Conversion",
            f"In-store conversion is {project.conversion_rate:.1%}. Improve menu presentation and "
            "broaden the category mix to lift the category match factor.",
        ))
    payback = float(results["payback_period_months"])
    if payback >= MAX_PAYBACK_MONTHS or payback > get_benchmark("payback_period_months"):
        candidates.append((
            "Investment",
            "Payback period exceeds the benchmark. Reduce initial investment or raise contribution per order.",
        ))
    if float(results["net_profit"]) < 0:
        candidates.append((
            "Profitability",
            "Monthly net profit is negative. Review the break-even scenarios and cut fixed costs first.",
        ))
    if impacts:
        top_name, top_impact = impacts[0]
        candidates.append((
            "Sensitivity",
            f"The most sensitive driver is {top_name} (average monthly net profit swing {top_impact:,.0f}). "
            "Put monitoring and control effort on this lever.",
        ))

    generic = [
        ("Promotion", "Use platform subsidy campaigns in measured steps and track their effect on order elasticity."),
        ("Menu", "Review the category mix and push higher-contribution products."),
        ("Platform", "Track delivery volume against the commission subsidy thresholds to unlock lower fees."),
        ("Operations", "Plan inventory and staffing around the weekday, weekend and holiday hourly curves."),
    ]
    for item in generic:
        if len(candidates) >= 3:
            break
        candidates.append(item)

    return [f"[{area}] {text}" for area, text in candidates[:5]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank parameters by their impact on monthly net profit and generate suggestions."""
    base_net = float(analysis_results["net_profit"])
    impacts: list[tuple[str, float]] = []
    for name in PARAMETER_ORDER:
        base_value = float(getattr(project, name))
        step = abs(base_value) * SENSITIVITY_STEP if base_value != 0 else SENSITIVITY_STEP
        changes = []
        for sign in (1.0, -1.0):
            clone = copy.deepcopy(project)
            setattr(clone, name, max(0.0, base_value + sign * step))
            pred = predict_daily_orders(clone)
            res = analyze_costs_and_profits(clone, pred)
            changes.append(abs(float(res["net_profit"]) - base_net))
        impacts.append((name, float(sum(changes) / len(changes))))

    impacts.sort(key=lambda pair: pair[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
