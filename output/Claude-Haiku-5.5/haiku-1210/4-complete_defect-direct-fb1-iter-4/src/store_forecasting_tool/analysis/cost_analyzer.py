"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Any

from ..core.project_models import (
    DAYS_PER_MONTH,
    FIELD_RANGES,
    Project,
    clamp,
    get_category_profile,
    normalize_categories,
)
from .prediction_engine import predict_daily_orders

DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP = 999999.0
# (monthly revenue threshold, ingredient cost discount) - highest threshold first
INGREDIENT_BULK_TIERS: tuple[tuple[float, float], ...] = ((300000.0, 0.05), (150000.0, 0.03))
# (daily order threshold, platform fee reduction) - highest threshold first
DELIVERY_SUBSIDY_TIERS: tuple[tuple[float, float], ...] = ((300.0, 0.01),)
SENSITIVITY_FACTORS: tuple[str, ...] = (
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
SENSITIVITY_STEP = 0.10


def _tier_discount(value: float, tiers: tuple[tuple[float, float], ...]) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def compute_economics(project: Project, daily_orders: float) -> dict[str, Any]:
    """Compute monthly economics for a given average daily order volume."""
    subsidy = project.platform_subsidy_rate
    price = project.avg_item_price * (1.0 - subsidy)
    daily = max(0.0, float(daily_orders))
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * price

    tier_notes: list[str] = []
    ingredient_discount = _tier_discount(revenue, INGREDIENT_BULK_TIERS)
    if ingredient_discount > 0:
        tier_notes.append(
            f"Bulk ingredient discount of {ingredient_discount:.0%} applied "
            "(monthly revenue reached the tier threshold)."
        )
    fee_reduction = _tier_discount(daily, DELIVERY_SUBSIDY_TIERS)
    if fee_reduction > 0:
        tier_notes.append(
            f"Delivery subsidy tier reached: platform fee reduced by {fee_reduction:.0%} points."
        )

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_ratio = max(0.0, project.platform_fee_rate - fee_reduction)

    unit_ingredient = price * ingredient_ratio
    unit_packaging = price * project.packaging_cost_ratio
    unit_commission = price * project.commission_rate
    unit_platform = price * platform_ratio
    unit_variable = unit_ingredient + unit_packaging + unit_commission + unit_platform
    contribution_per_order = price - unit_variable

    monthly_ingredient = unit_ingredient * monthly_orders
    monthly_packaging = unit_packaging * monthly_orders
    monthly_commission = unit_commission * monthly_orders
    monthly_platform = unit_platform * monthly_orders
    monthly_variable = unit_variable * monthly_orders

    monthly_depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + monthly_depreciation
    )

    gross_profit = revenue - monthly_ingredient - monthly_packaging
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    monthly_contribution = monthly_orders * contribution_per_order
    net_profit = monthly_contribution - monthly_fixed
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0

    investment = project.initial_investment
    if investment <= 0:
        payback = 0.0
        never_pays_back = False
    elif net_profit <= 0:
        payback = PAYBACK_CAP_MONTHS
        never_pays_back = True
    else:
        raw_payback = investment / net_profit
        never_pays_back = raw_payback >= PAYBACK_CAP_MONTHS
        payback = min(raw_payback, PAYBACK_CAP_MONTHS)

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = BREAK_EVEN_CAP

    return {
        "customer_unit_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_ingredient_cost": monthly_ingredient,
        "monthly_packaging_cost": monthly_packaging,
        "monthly_commission": monthly_commission,
        "monthly_platform_fee": monthly_platform,
        "monthly_variable_cost": monthly_variable,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "monthly_depreciation": monthly_depreciation,
        "monthly_fixed_cost": monthly_fixed,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "unit_variable_cost": unit_variable,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "monthly_contribution": monthly_contribution,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "never_pays_back": never_pays_back,
        "break_even_daily_orders": break_even_daily,
        "tier_adjustments": tier_notes,
    }


def _category_contribution(project: Project, economics: dict[str, Any]) -> dict[str, dict[str, float]]:
    shares = normalize_categories(project.categories)
    if not shares:
        return {}
    price = economics["customer_unit_price"]
    variable_ratio = economics["unit_variable_cost"] / price if price > 0 else 0.0
    weighted_index = sum(share * get_category_profile(name)[0] for name, share in shares.items())
    result: dict[str, dict[str, float]] = {}
    for name, share in shares.items():
        index = get_category_profile(name)[0]
        unit_price = price * index / weighted_index if weighted_index > 0 else price
        unit_variable = unit_price * variable_ratio
        result[name] = {
            "share": share,
            "unit_price": unit_price,
            "unit_contribution": unit_price - unit_variable,
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict[str, Any]) -> dict[str, Any]:
    """Run cost structure and profit analysis on top of the order forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    economics = compute_economics(project, daily_orders)
    result: dict[str, Any] = dict(prediction_results)
    result.update(economics)
    result["predicted_daily_orders"] = daily_orders
    result["avg_item_price"] = economics["customer_unit_price"]
    result["category_contribution"] = _category_contribution(project, economics)
    return result


def build_break_even_scenarios(analysis_results: dict[str, Any],
                               multipliers: tuple[float, ...] = (0.5, 0.75, 1.0, 1.25, 1.5)
                               ) -> list[dict[str, Any]]:
    """Profit and cost outcomes under different order volume scenarios."""
    price = float(analysis_results["customer_unit_price"])
    unit_variable = float(analysis_results["unit_variable_cost"])
    fixed = float(analysis_results["monthly_fixed_cost"])
    predicted = float(analysis_results["predicted_daily_orders"])
    rows: list[dict[str, Any]] = []
    for multiplier in multipliers:
        orders = predicted * multiplier
        revenue = orders * DAYS_PER_MONTH * price
        total_cost = fixed + orders * DAYS_PER_MONTH * unit_variable
        rows.append({
            "scenario": f"{multiplier:.0%} of forecast",
            "daily_orders": orders,
            "monthly_revenue": revenue,
            "monthly_total_cost": total_cost,
            "monthly_net_profit": revenue - total_cost,
        })
    return rows


def _net_profit_for(project: Project) -> float:
    orders = predict_daily_orders(project)["predicted_daily_orders"]
    return float(compute_economics(project, orders)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    """Rank factors by the change in monthly net profit caused by a +10% change.

    Returns {"suggestions": [...], "sensitivity_analysis": [(factor, delta_net_profit), ...]}
    sorted by absolute impact (largest first).
    """
    base_profit = float(analysis_results["net_profit"])
    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            impacts.append((factor, 0.0))
            continue
        low, high = FIELD_RANGES[factor]
        new_value = clamp(base_value * (1.0 + SENSITIVITY_STEP), low, high)
        changed = dataclasses.replace(project, **{factor: new_value})
        impacts.append((factor, _net_profit_for(changed) - base_profit))
    impacts.sort(key=lambda pair: abs(pair[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(project: Project, analysis: dict[str, Any],
                       impacts: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    revenue = float(analysis["monthly_revenue"])
    gross_margin = float(analysis["gross_profit_margin"])
    predicted = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    if gross_margin < 0.60:
        suggestions.append(
            f"Gross profit margin is {gross_margin:.1%}, below the 60% benchmark. Negotiate "
            "ingredient prices, tighten portion control, or raise item prices."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.12:
            suggestions.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark 8%-12%). Consider a lower-rent "
                "site or a renegotiated lease."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.30:
            suggestions.append(
                f"Labor takes {labor_ratio:.1%} of revenue (benchmark up to 30%). Review shift "
                "scheduling and staffing levels."
            )

    if analysis["never_pays_back"]:
        suggestions.append(
            "The investment is not recovered under current assumptions. Increase order volume "
            "or reduce fixed costs before committing capital."
        )
    elif float(analysis["payback_period_months"]) > 36:
        suggestions.append(
            f"Payback period is {analysis['payback_period_months']:.1f} months, longer than 36 "
            "months. Improve margins or order volume to shorten it."
        )

    if predicted < break_even:
        shortfall = break_even - predicted
        suggestions.append(
            f"Predicted orders ({predicted:.1f}/day) are below break-even ({break_even:.1f}/day) "
            f"by {shortfall:.1f} orders per day. Focus on exposure and conversion."
        )
    else:
        suggestions.append(
            f"Predicted orders ({predicted:.1f}/day) exceed break-even ({break_even:.1f}/day), "
            "giving a safety margin for demand fluctuations."
        )

    if impacts and impacts[0][1] != 0:
        top_factor, top_delta = impacts[0]
        direction = "increase" if top_delta > 0 else "decrease"
        suggestions.append(
            f"The most sensitive factor is {top_factor}: a +10% change moves monthly net profit by "
            f"{top_delta:+,.0f}, so the store should prioritise managing it ({direction} is favourable "
            "when positive)."
        )

    if project.platform_subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy rate is {project.platform_subsidy_rate:.1%}; check that the "
            "volume uplift justifies the cost borne by the store."
        )
    if project.commission_rate + project.platform_fee_rate > 0.20:
        suggestions.append(
            "Combined commission and platform fees exceed 20% of sales; prioritise in-store and "
            "private-domain channels to reduce dependence on delivery platforms."
        )

    if not suggestions:
        suggestions.append(
            "Store economics are within benchmarks; maintain current operations and monitor order volume."
        )
    return suggestions
