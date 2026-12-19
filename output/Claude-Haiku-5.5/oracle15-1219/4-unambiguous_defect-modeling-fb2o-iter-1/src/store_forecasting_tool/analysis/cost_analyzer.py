"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Mapping, Optional, Tuple

from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DEPRECIATION_MONTHS = 36
SENSITIVITY_PERTURBATION = 0.10
MAX_SUGGESTIONS = 5
SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
    "subsidy_rate",
    "category_influence_factor",
)


def _tier_discounts(project: Any, monthly_revenue: float) -> Tuple[Dict[str, float], List[Dict[str, Any]]]:
    """Select, per cost target, the highest tier whose threshold the monthly revenue reaches."""
    chosen: Dict[str, Any] = {}
    for rule in project.tiered_cost_rules:
        if monthly_revenue >= rule.threshold_value:
            best = chosen.get(rule.target)
            if best is None or rule.threshold_value >= best.threshold_value:
                chosen[rule.target] = rule
    discounts = {target: rule.discount_rate for target, rule in chosen.items()}
    applied = [
        {
            "target": target,
            "threshold_value": rule.threshold_value,
            "discount_rate": rule.discount_rate,
            "description": rule.description,
        }
        for target, rule in chosen.items()
    ]
    return discounts, applied


def analyze_costs_and_profits(project: Any, prediction_results: Mapping[str, Any]) -> dict:
    """Compute monthly P&L, KPIs, break-even point and contribution margins."""
    days = int(project.operating_days)
    orders_per_day = float(prediction_results["average_daily_orders"])
    price = float(prediction_results["subsidized_unit_price"])

    monthly_orders = orders_per_day * days
    monthly_revenue = monthly_orders * price
    discounts, applied_tiers = _tier_discounts(project, monthly_revenue)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - discounts.get("ingredient", 0.0))
    packaging_ratio = project.packaging_cost_ratio * (1.0 - discounts.get("packaging", 0.0))
    commission_ratio = project.commission_rate * (1.0 - discounts.get("commission", 0.0))
    platform_ratio = project.platform_fee_rate * (1.0 - discounts.get("platform_fee", 0.0))
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    variable_costs = {
        "ingredients": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
    }
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_personnel_salary": project.monthly_labor_cost,
        "promotion": project.monthly_marketing_cost,
        "equipment_depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    total_variable = sum(variable_costs.values())
    total_fixed = sum(fixed_costs.values())

    gross_profit = monthly_revenue - variable_costs["ingredients"] - variable_costs["packaging"]
    gross_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - total_variable - total_fixed
    net_margin = net_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = math.inf

    variable_per_order = price * variable_ratio
    contribution_per_order = price - variable_per_order
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0

    if contribution_per_order > 0 and days > 0:
        break_even_daily = total_fixed / (contribution_per_order * days)
        break_even_monthly_revenue = break_even_daily * days * price
    elif total_fixed <= 0:
        break_even_daily = 0.0
        break_even_monthly_revenue = 0.0
    else:
        break_even_daily = math.inf
        break_even_monthly_revenue = math.inf

    total_share = sum(project.categories.values()) or 1.0
    category_contribution = {
        name: contribution_per_order * (ratio / total_share)
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": orders_per_day,
        "avg_item_price": price,
        "list_item_price": float(project.avg_item_price),
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": total_variable,
        "monthly_fixed_cost": total_fixed,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_monthly_revenue,
        "operating_days": days,
        "ingredient_cost_ratio_effective": ingredient_ratio,
        "cost_breakdown": {
            "variable": variable_costs,
            "fixed": fixed_costs,
        },
        "category_unit_contribution": category_contribution,
        "applied_tiers": applied_tiers,
    }


def _evaluate(project: Any, overrides: Optional[Mapping[str, float]] = None) -> dict:
    clone = copy.deepcopy(project)
    for attribute, value in (overrides or {}).items():
        setattr(clone, attribute, value)
    prediction = predict_daily_orders(clone)
    return analyze_costs_and_profits(clone, prediction)


def _build_suggestions(
    project: Any,
    results: Mapping[str, Any],
    ranking: List[Tuple[str, float]],
) -> List[str]:
    candidates: List[Tuple[int, str]] = []
    revenue = float(results["monthly_revenue"])
    net_profit = float(results["net_profit"])

    if net_profit < 0:
        candidates.append((0, (
            f"Monthly net profit is negative ({net_profit:,.0f}); reduce fixed costs or "
            "raise daily order volume before committing to expansion."
        )))

    payback = float(results["payback_period_months"])
    payback_ref = BENCHMARKS["payback_period_months"].value
    if not math.isfinite(payback):
        candidates.append((1, "The store never pays back the initial investment at current parameters; "
                              "re-plan the investment scale or the cost structure."))
    elif payback > payback_ref:
        candidates.append((1, (
            f"Payback period of {payback:.1f} months exceeds the {payback_ref:.0f}-month reference; "
            "consider a lower initial investment or faster volume ramp-up."
        )))

    gross_margin = float(results["gross_profit_margin"])
    gross_ref = BENCHMARKS["gross_profit_margin"].value
    if gross_margin < gross_ref:
        candidates.append((2, (
            f"Gross profit margin of {gross_margin:.1f}% is below the {gross_ref:.0f}% reference; "
            "review pricing, portion control and menu mix."
        )))

    ingredient_ratio = float(results["ingredient_cost_ratio_effective"])
    ingredient_ref = BENCHMARKS["ingredient_cost_ratio"].value
    if ingredient_ratio > ingredient_ref:
        candidates.append((3, (
            f"Ingredient cost ratio of {ingredient_ratio:.0%} exceeds the {ingredient_ref:.0%} reference; "
            "negotiate bulk purchasing and use tiered ingredient discounts."
        )))

    if revenue > 0:
        labor_share = project.monthly_labor_cost / revenue
        labor_ref = BENCHMARKS["labor_cost_ratio"].value
        if labor_share > labor_ref:
            candidates.append((4, (
                f"Labor cost is {labor_share:.0%} of revenue versus the {labor_ref:.0%} reference; "
                "optimise shift scheduling and core staffing levels."
            )))
        rent_share = project.monthly_rent / revenue
        rent_ref = BENCHMARKS["rent_cost_ratio"].value
        if rent_share > rent_ref:
            candidates.append((4, (
                f"Rent is {rent_share:.0%} of revenue versus the {rent_ref:.0%} reference; "
                "renegotiate the lease or seek a location with better traffic."
            )))

    channel_fees = project.commission_rate + project.platform_fee_rate
    channel_ref = BENCHMARKS["channel_fee_ratio"].value
    if channel_fees > channel_ref:
        candidates.append((5, (
            f"Commission and platform fees total {channel_fees:.0%} of price; "
            "shift part of the demand to direct channels or renegotiate platform terms."
        )))

    conversion_ref = BENCHMARKS["conversion_rate"].value
    if project.conversion_rate < conversion_ref:
        candidates.append((5, (
            f"Order conversion of {project.conversion_rate:.0%} is below the {conversion_ref:.0%} reference; "
            "improve menu presentation, service speed and promotion targeting."
        )))

    if ranking:
        top_name, top_impact = ranking[0]
        candidates.append((6, (
            f"Most sensitive driver is '{top_name}': a 10% change moves monthly net profit by "
            f"{top_impact:,.0f}; manage this factor first."
        )))

    candidates.sort(key=lambda item: item[0])
    texts = [text for _, text in candidates][:MAX_SUGGESTIONS]
    if not texts:
        texts = ["Operating metrics are within benchmark ranges; maintain the current strategy and monitor monthly."]
    return texts


def perform_sensitivity_analysis(project: Any, analysis_results: Mapping[str, Any]) -> dict:
    """Rank profit drivers by impact of a 10% change and generate improvement suggestions."""
    base = _evaluate(project)
    base_net = float(base["net_profit"])

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = getattr(project, factor, None)
        if value is None or float(value) == 0.0:
            impacts.append((factor, 0.0))
            continue
        perturbed_value = float(value) * (1.0 + SENSITIVITY_PERTURBATION)
        perturbed = _evaluate(project, {factor: perturbed_value})
        impact = abs(float(perturbed["net_profit"]) - base_net)
        impacts.append((factor, round(impact, 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    merged = {**base, **dict(analysis_results or {})}
    suggestions = _build_suggestions(project, merged, impacts)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": impacts,
    }
