"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project, default_tiered_rules

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10
TARGET_GROSS_MARGIN = 0.65
TARGET_RENT_RATIO = 0.12
TARGET_LABOR_RATIO = 0.25
TARGET_CHANNEL_RATIO = 0.10
TARGET_PAYBACK_MONTHS = 36.0
MIN_SUGGESTIONS = 3
MAX_SUGGESTIONS = 5
INF = float("inf")
EPS = 1e-9


def select_tier_discount(project: Project, monthly_orders: float) -> Tuple[float, str]:
    """Highest tiered cost rule reached by the monthly order volume."""
    rules = project.tiered_cost_rules or default_tiered_rules()
    applicable = [r for r in rules if monthly_orders >= float(r.threshold)]
    if not applicable:
        return 0.0, "No tiered cost rule reached"
    best = max(applicable, key=lambda r: float(r.threshold))
    description = best.rule_description or f"Tier reached at {float(best.threshold):g} orders/month"
    return float(best.discount_rate), description


def _compute_economics(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Monthly economics for given daily orders and unit price."""
    daily_orders = max(0.0, float(daily_orders))
    unit_price = max(0.0, float(unit_price))
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    tier_discount, tier_description = select_tier_discount(project, monthly_orders)
    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - tier_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    variable_breakdown = {
        "ingredients": revenue * ingredient_ratio,
        "packaging": revenue * packaging_ratio,
        "commission": revenue * commission_ratio,
        "platform_fee": revenue * platform_ratio,
    }
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "equipment_depreciation": depreciation,
        "core_labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
    }
    variable_cost = sum(variable_breakdown.values())
    fixed_cost = sum(fixed_breakdown.values())

    gross_profit = revenue * (1.0 - ingredient_ratio - packaging_ratio)
    gross_margin = gross_profit / revenue if revenue > EPS else 0.0
    net_profit = revenue - variable_cost - fixed_cost
    payback = float(project.initial_investment) / net_profit if net_profit > EPS else INF
    contribution_per_order = unit_price * (1.0 - variable_ratio)

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "monthly_variable_cost": variable_cost,
        "monthly_fixed_cost": fixed_cost,
        "variable_breakdown": variable_breakdown,
        "fixed_breakdown": fixed_breakdown,
        "variable_cost_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "tier_discount_rate": tier_discount,
        "tier_description": tier_description,
    }


def _break_even(fixed_cost: float, contribution_per_order: float, unit_price: float) -> Tuple[float, float]:
    """Return (break-even daily orders, break-even monthly revenue)."""
    if contribution_per_order <= EPS:
        return INF, INF
    monthly_orders = fixed_cost / contribution_per_order
    return monthly_orders / DAYS_PER_MONTH, monthly_orders * unit_price


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Cost structure, gross margin, net profit, payback and break-even analysis.

    No returned value is None; a project that never pays back yields an infinite payback period.
    """
    daily_orders = max(0.0, float(prediction_results["average_daily_orders"]))
    default_price = float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))
    unit_price = float(prediction_results.get("adjusted_unit_price", default_price))

    econ = _compute_economics(project, daily_orders, unit_price)
    be_daily, be_revenue = _break_even(
        econ["monthly_fixed_cost"], econ["contribution_per_order"], unit_price
    )

    total_share = sum(max(0.0, float(v)) for v in project.categories.values())
    unit_contribution: Dict[str, float] = {}
    for name, ratio in project.categories.items():
        if float(ratio) <= 0:
            continue
        share = float(ratio) / total_share if total_share > 0 else 0.0
        unit_contribution[str(name)] = econ["contribution_per_order"] * share

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": econ["payback_period_months"],
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_orders": econ["monthly_orders"],
        "monthly_variable_cost": econ["monthly_variable_cost"],
        "monthly_fixed_cost": econ["monthly_fixed_cost"],
        "fixed_cost_breakdown": econ["fixed_breakdown"],
        "variable_cost_breakdown": econ["variable_breakdown"],
        "variable_cost_ratio": econ["variable_cost_ratio"],
        "contribution_per_order": econ["contribution_per_order"],
        "break_even_daily_orders": be_daily,
        "break_even_monthly_revenue": be_revenue,
        "tier_discount_rate": econ["tier_discount_rate"],
        "tier_description": econ["tier_description"],
        "unit_contribution_by_category": unit_contribution,
    }


def _net_profit(project: Project, daily_orders: float, unit_price: float) -> float:
    return _compute_economics(project, daily_orders, unit_price)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank key factors by their impact on monthly net profit and generate improvement suggestions."""
    orders = max(0.0, float(analysis_results["predicted_daily_orders"]))
    price = float(analysis_results["avg_item_price"])
    base_econ = _compute_economics(project, orders, price)
    base_net = base_econ["net_profit"]

    def scaled_attribute(attr: str):
        def run(multiplier: float) -> float:
            changed = replace(project, **{attr: float(getattr(project, attr)) * multiplier})
            return _net_profit(changed, orders, price)
        return run

    factors = [
        ("Daily order volume", lambda m: _net_profit(project, orders * m, price)),
        ("Average unit price", lambda m: _net_profit(project, orders, price * m)),
        ("Ingredient cost ratio", scaled_attribute("ingredient_cost_ratio")),
        ("Packaging cost ratio", scaled_attribute("packaging_cost_ratio")),
        ("Commission rate", scaled_attribute("commission_rate")),
        ("Platform fee rate", scaled_attribute("platform_fee_rate")),
        ("Monthly rent", scaled_attribute("monthly_rent")),
        ("Monthly labor cost", scaled_attribute("monthly_labor_cost")),
        ("Monthly marketing cost", scaled_attribute("monthly_marketing_cost")),
        ("Initial investment", scaled_attribute("initial_investment")),
    ]

    sensitivity: List[Tuple[str, float]] = []
    for name, fn in factors:
        up = fn(1.0 + SENSITIVITY_STEP)
        down = fn(1.0 - SENSITIVITY_STEP)
        impact = max(abs(up - base_net), abs(down - base_net))
        sensitivity.append((name, round(float(impact), 2)))
    sensitivity.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, orders, price, base_econ, sensitivity, analysis_results)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(
    project: Project,
    orders: float,
    price: float,
    econ: Dict[str, Any],
    sensitivity: List[Tuple[str, float]],
    analysis_results: Dict[str, Any],
) -> List[str]:
    suggestions: List[str] = []
    revenue = econ["monthly_revenue"]

    if sensitivity:
        top_name, top_impact = sensitivity[0]
        suggestions.append(
            f"Priority lever: '{top_name}' has the largest effect on monthly net profit "
            f"(a 10% change moves it by about CNY {top_impact:,.0f}); tighten control and "
            "monitoring of this item first."
        )

    gross = econ["gross_profit_margin"]
    if gross < TARGET_GROSS_MARGIN:
        suggestions.append(
            f"Gross margin of {gross:.1%} is below the {TARGET_GROSS_MARGIN:.0%} benchmark; "
            "renegotiate supplier contracts, use bulk-purchasing tiers and reduce ingredient "
            "and packaging waste."
        )

    if revenue > EPS:
        rent_ratio = econ["fixed_breakdown"]["rent"] / revenue
        labor_ratio = econ["fixed_breakdown"]["core_labor"] / revenue
        channel_ratio = (float(project.commission_rate) + float(project.platform_fee_rate))
        if rent_ratio > TARGET_RENT_RATIO:
            suggestions.append(
                f"Rent accounts for {rent_ratio:.1%} of revenue (benchmark <= {TARGET_RENT_RATIO:.0%}); "
                "renegotiate the lease or grow traffic to dilute the fixed rent burden."
            )
        if labor_ratio > TARGET_LABOR_RATIO:
            suggestions.append(
                f"Core labor takes {labor_ratio:.1%} of revenue (benchmark <= {TARGET_LABOR_RATIO:.0%}); "
                "align shift scheduling with the weekday, weekend and holiday volume curves."
            )
        if channel_ratio > TARGET_CHANNEL_RATIO:
            suggestions.append(
                f"Delivery commission and platform fees total {channel_ratio:.1%} of revenue; "
                "expand private-domain ordering and membership to reduce channel dependence."
            )

    be_daily = analysis_results.get("break_even_daily_orders", INF)
    if math.isfinite(be_daily) and orders > 0 and be_daily > 0.7 * orders:
        suggestions.append(
            f"Break-even volume is {be_daily:.1f} orders/day against a forecast of {orders:.1f}; "
            "the safety margin is thin, so invest in traffic and conversion before expansion."
        )

    payback = econ["payback_period_months"]
    if payback > TARGET_PAYBACK_MONTHS:
        payback_text = "never" if math.isinf(payback) else f"{payback:.1f} months"
        suggestions.append(
            f"Payback period is {payback_text} (target <= {TARGET_PAYBACK_MONTHS:.0f} months); "
            "review the initial investment or raise the average unit price."
        )

    subsidy = float(project.platform_subsidy_rate)
    uplift = float(project.price_elasticity) * subsidy
    suggestions.append(
        f"The platform subsidy of {subsidy:.0%} with elasticity {float(project.price_elasticity):.2f} "
        f"lifts demand by about {uplift:.1%}; test a smaller subsidy to protect unit economics."
    )

    extras = [
        "Introduce volume-based bulk purchasing tiers so ingredient costs fall as monthly orders grow.",
        "Shift the category mix toward higher-contribution items to improve the unit contribution.",
        "Track in-store and order conversion rates weekly to detect demand drift early.",
        "Use the holiday volume curve to plan promotions and extra inventory for peak days.",
    ]
    result = suggestions[:MAX_SUGGESTIONS]
    for extra in extras:
        if len(result) >= MIN_SUGGESTIONS:
            break
        result.append(extra)
    return result
