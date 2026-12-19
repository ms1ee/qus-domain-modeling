"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Tuple

from ..core.benchmarks import (
    BENCHMARKS,
    BULK_INGREDIENT_TIERS,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_PER_ORDER,
    DELIVERY_SUBSIDY_THRESHOLD,
    DEPRECIATION_MONTHS,
    MAX_PAYBACK_MONTHS,
    MAX_SUGGESTIONS,
    NO_BREAK_EVEN_ORDERS,
    SENSITIVITY_FACTORS,
    SENSITIVITY_STEP,
)
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders


def bulk_ingredient_multiplier(daily_orders: float) -> float:
    """Tiered ingredient discount for bulk purchasing."""
    for threshold, multiplier in BULK_INGREDIENT_TIERS:
        if daily_orders >= threshold:
            return multiplier
    return 1.0


def delivery_subsidy_per_order(daily_orders: float) -> float:
    """Delivery subsidy income per order once the volume threshold is reached."""
    return DELIVERY_SUBSIDY_PER_ORDER if daily_orders >= DELIVERY_SUBSIDY_THRESHOLD else 0.0


def compute_unit_economics(project: Project, daily_orders: float) -> Dict[str, float]:
    """Per-order economics: fixed/variable split and contribution margin."""
    price = project.avg_item_price * (1.0 - project.subsidy_rate)
    tier = bulk_ingredient_multiplier(daily_orders)
    ingredient = price * project.ingredient_cost_ratio * tier
    packaging = price * project.packaging_cost_ratio
    commission = price * project.commission_rate
    platform_fee = price * project.platform_fee_rate
    subsidy_income = delivery_subsidy_per_order(daily_orders)

    gross_profit = price - ingredient - packaging
    contribution = gross_profit - commission - platform_fee + subsidy_income
    margin = contribution / price if price > 0 else 0.0

    return {
        "price": price,
        "ingredient": ingredient,
        "packaging": packaging,
        "commission": commission,
        "platform_fee": platform_fee,
        "delivery_subsidy": subsidy_income,
        "bulk_ingredient_multiplier": tier,
        "gross_profit_per_order": gross_profit,
        "contribution_per_order": contribution,
        "contribution_margin": margin,
    }


def _payback_months(initial_investment: float, monthly_net: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if monthly_net <= 0:
        return MAX_PAYBACK_MONTHS
    return min(initial_investment / monthly_net, MAX_PAYBACK_MONTHS)


def _break_even_orders(monthly_fixed: float, contribution_per_order: float) -> float:
    if contribution_per_order <= 0:
        return NO_BREAK_EVEN_ORDERS
    return min(monthly_fixed / (contribution_per_order * DAYS_PER_MONTH), NO_BREAK_EVEN_ORDERS)


def compute_monthly_metrics(project: Project, daily_orders: float) -> Dict[str, Any]:
    """Monthly revenue, profit, fixed costs, payback and break-even for a daily order volume."""
    ue = compute_unit_economics(project, daily_orders)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * ue["price"]
    monthly_gross_profit = monthly_orders * ue["gross_profit_per_order"]
    gross_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
    }
    monthly_fixed = sum(fixed_breakdown.values())
    monthly_contribution = monthly_orders * ue["contribution_per_order"]
    net_profit = monthly_contribution - monthly_fixed

    return {
        "unit_economics": ue,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "gross_profit_margin": gross_margin,
        "fixed_cost_breakdown": fixed_breakdown,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_contribution": monthly_contribution,
        "net_profit": net_profit,
        "payback_period_months": _payback_months(project.initial_investment, net_profit),
        "break_even_daily_orders": _break_even_orders(monthly_fixed, ue["contribution_per_order"]),
    }


def _category_contribution(project: Project, monthly_contribution: float, unit_contribution: float) -> Dict[str, Dict[str, float]]:
    total = sum(project.categories.values()) or 1.0
    result: Dict[str, Dict[str, float]] = {}
    for cat, ratio in project.categories.items():
        share = ratio / total
        result[cat] = {
            "order_share": float(share),
            "unit_contribution": float(unit_contribution),
            "monthly_contribution": float(monthly_contribution * share),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyse cost structure and profitability for the predicted order volume."""
    daily = float(prediction_results.get("predicted_daily_orders", 0.0))
    metrics = compute_monthly_metrics(project, daily)
    ue = metrics["unit_economics"]

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": float(ue["price"]),
        "gross_profit_margin": float(metrics["gross_profit_margin"]),
        "net_profit": float(metrics["net_profit"]),
        "payback_period_months": float(metrics["payback_period_months"]),
        "break_even_daily_orders": float(metrics["break_even_daily_orders"]),
        "monthly_orders": float(metrics["monthly_orders"]),
        "monthly_revenue": float(metrics["monthly_revenue"]),
        "monthly_gross_profit": float(metrics["monthly_gross_profit"]),
        "monthly_contribution": float(metrics["monthly_contribution"]),
        "monthly_fixed_costs": float(metrics["monthly_fixed_costs"]),
        "fixed_cost_breakdown": dict(metrics["fixed_cost_breakdown"]),
        "cost_breakdown_per_order": {
            "ingredient": float(ue["ingredient"]),
            "packaging": float(ue["packaging"]),
            "commission": float(ue["commission"]),
            "platform_fee": float(ue["platform_fee"]),
            "delivery_subsidy_income": float(ue["delivery_subsidy"]),
        },
        "gross_profit_per_order": float(ue["gross_profit_per_order"]),
        "contribution_per_order": float(ue["contribution_per_order"]),
        "contribution_margin": float(ue["contribution_margin"]),
        "bulk_ingredient_multiplier": float(ue["bulk_ingredient_multiplier"]),
        "category_match": float(prediction_results.get("category_match", 0.0)),
        "location_factor": float(prediction_results.get("location_factor", 1.0)),
        "period_order_volumes": dict(prediction_results.get("period_order_volumes", {})),
        "category_contribution": _category_contribution(
            project, metrics["monthly_contribution"], ue["contribution_per_order"]
        ),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    daily = float(prediction["predicted_daily_orders"])
    return float(compute_monthly_metrics(project, daily)["net_profit"])


def _scaled_project(project: Project, factor: str, multiplier: float) -> Project:
    value = float(getattr(project, factor)) * multiplier
    return dataclasses.replace(project, **{factor: value})


def _build_suggestions(project: Project, results: Dict[str, Any], sensitivity: List[Tuple[str, float]]) -> List[str]:
    issues: List[Tuple[float, str]] = []

    def add(severity: float, text: str) -> None:
        issues.append((float(severity), text))

    revenue = float(results.get("monthly_revenue", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    net = float(results.get("net_profit", 0.0))
    margin = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    break_even = float(results.get("break_even_daily_orders", NO_BREAK_EVEN_ORDERS))
    category_match = float(results.get("category_match", 1.0))

    ing_high = BENCHMARKS["ingredient_cost_ratio"][1]
    if project.ingredient_cost_ratio > ing_high:
        add(
            (project.ingredient_cost_ratio - ing_high) / ing_high,
            f"Reduce ingredient cost ratio from {project.ingredient_cost_ratio:.1%} to below {ing_high:.0%} "
            "through bulk purchasing and menu engineering.",
        )

    pack_high = BENCHMARKS["packaging_cost_ratio"][1]
    if project.packaging_cost_ratio > pack_high:
        add(
            (project.packaging_cost_ratio - pack_high) / pack_high,
            f"Cut packaging cost ratio from {project.packaging_cost_ratio:.1%} by switching to standardised packaging.",
        )

    platform_high = BENCHMARKS["commission_rate"][1] + BENCHMARKS["platform_fee_rate"][1]
    platform_total = project.commission_rate + project.platform_fee_rate
    if platform_total > platform_high:
        add(
            (platform_total - platform_high) / platform_high,
            f"Renegotiate delivery commission and platform fees (currently {platform_total:.1%}) "
            "or shift orders toward direct channels.",
        )

    rent_ratio = project.monthly_rent / revenue if revenue > 0 else 1.0
    rent_high = BENCHMARKS["rent_revenue_ratio"][1]
    if rent_ratio > rent_high:
        add(
            (rent_ratio - rent_high) / rent_high,
            f"Rent accounts for {rent_ratio:.1%} of revenue; review lease terms or relocation options.",
        )

    labor_ratio = project.monthly_labor_cost / revenue if revenue > 0 else 1.0
    labor_high = BENCHMARKS["labor_revenue_ratio"][1]
    if labor_ratio > labor_high:
        add(
            (labor_ratio - labor_high) / labor_high,
            f"Labor cost is {labor_ratio:.1%} of revenue; optimise shift scheduling and cross-train staff.",
        )

    marketing_ratio = project.monthly_marketing_cost / revenue if revenue > 0 else 1.0
    marketing_high = BENCHMARKS["marketing_revenue_ratio"][1]
    if marketing_ratio > marketing_high:
        add(
            (marketing_ratio - marketing_high) / marketing_high,
            f"Marketing spend is {marketing_ratio:.1%} of revenue; focus promotions on high-return channels.",
        )

    margin_low = BENCHMARKS["gross_profit_margin"][0]
    if margin < margin_low:
        add(
            (margin_low - margin) / margin_low,
            f"Gross profit margin of {margin:.1%} is below the {margin_low:.0%} benchmark; "
            "adjust pricing or reduce variable costs.",
        )

    conv_low = BENCHMARKS["conversion_rate"][0]
    if project.conversion_rate < conv_low:
        add(
            (conv_low - project.conversion_rate) / conv_low,
            f"In-store conversion of {project.conversion_rate:.1%} is below {conv_low:.0%}; "
            "improve storefront presentation and menu visibility.",
        )

    if category_match < 0.7:
        add(
            0.7 - category_match,
            "Category mix is unbalanced; rebalance main, side and drink proportions toward a diversified structure.",
        )

    payback_high = BENCHMARKS["payback_months"][1]
    if payback > payback_high:
        add(
            payback / payback_high - 1.0,
            f"Payback period of {'> ' + str(int(MAX_PAYBACK_MONTHS)) if payback >= MAX_PAYBACK_MONTHS else f'{payback:.1f}'} "
            f"months exceeds the {payback_high:.0f}-month target; reduce upfront investment or raise contribution.",
        )

    if break_even < NO_BREAK_EVEN_ORDERS and break_even > predicted:
        add(
            (break_even - predicted) / max(predicted, 1.0),
            f"Break-even requires {break_even:.0f} orders/day versus {predicted:.0f} forecast; "
            "increase traffic or average order value.",
        )

    if net < 0:
        add(5.0, f"Monthly net profit is negative ({net:,.0f}); the store is loss-making under current assumptions.")

    issues.sort(key=lambda item: item[0], reverse=True)
    if not issues:
        top = sensitivity[0][0] if sensitivity else "avg_item_price"
        return [
            f"All key indicators are within industry benchmarks; keep monitoring the top profit driver '{top}'."
        ]
    count = min(MAX_SUGGESTIONS, len(issues))
    return [text for _, text in issues[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and generate suggestions.

    Each factor is perturbed by +/- SENSITIVITY_STEP; the impact is the percentage
    change in net profit per 1% change in the factor (elasticity).
    """
    baseline = float(analysis_results.get("net_profit", _net_profit_for(project)))
    denominator = abs(baseline) if abs(baseline) > 1e-9 else 1.0

    pairs: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        net_up = _net_profit_for(_scaled_project(project, factor, 1.0 + SENSITIVITY_STEP))
        net_down = _net_profit_for(_scaled_project(project, factor, 1.0 - SENSITIVITY_STEP))
        impact = (net_up - net_down) / (2.0 * SENSITIVITY_STEP * denominator)
        pairs.append((factor, round(float(impact), 4)))

    pairs.sort(key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, pairs)
    return {"suggestions": suggestions, "sensitivity_analysis": pairs}
