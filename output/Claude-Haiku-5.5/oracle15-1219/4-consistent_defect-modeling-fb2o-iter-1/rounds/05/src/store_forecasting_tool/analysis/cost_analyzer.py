"""Cost structure, contribution margin, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import SENSITIVITY_PARAMETERS, Project
from ..core.validation import compare_with_benchmarks
from .prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SCENARIO_RATIOS: Tuple[float, ...] = (0.50, 0.75, 1.00, 1.25, 1.50)
INF = float("inf")


@dataclass(frozen=True)
class CostTier:
    """A tiered cost-structure rule: discount applies once the threshold is reached."""

    threshold: float
    discount_rate: float
    tier_type: str


BULK_PURCHASE_TIERS: Tuple[CostTier, ...] = (
    CostTier(0.0, 0.0, "bulk_purchase"),
    CostTier(80000.0, 0.03, "bulk_purchase"),
    CostTier(150000.0, 0.06, "bulk_purchase"),
)  # threshold on monthly revenue (CNY): ingredient discount

DELIVERY_SUBSIDY_TIERS: Tuple[CostTier, ...] = (
    CostTier(0.0, 0.0, "delivery_subsidy"),
    CostTier(150.0, 0.01, "delivery_subsidy"),
    CostTier(300.0, 0.02, "delivery_subsidy"),
)  # threshold on daily orders: platform fee reduction

GENERIC_SUGGESTIONS: Tuple[str, ...] = (
    "Track actual daily orders against the forecast each week and recalibrate the conversion assumptions.",
    "Schedule staffing around the weekday, weekend and holiday volume curves.",
    "Review the category mix each quarter so that category influence stays aligned with demand.",
)


def select_tier_discount(value: float, tiers: Sequence[CostTier]) -> float:
    """Return the discount of the highest tier whose threshold is reached."""
    discount = 0.0
    for tier in sorted(tiers, key=lambda t: t.threshold):
        if value >= tier.threshold:
            discount = tier.discount_rate
    return discount


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, object]) -> dict:
    """Compute monthly P&L, unit contribution, break-even and scenario results."""
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("avg_item_price", project.avg_item_price))

    monthly_orders = orders * DAYS_PER_MONTH
    pre_tier_revenue = monthly_orders * price
    bulk_discount = select_tier_discount(pre_tier_revenue, BULK_PURCHASE_TIERS)
    delivery_discount = select_tier_discount(orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_rate = project.ingredient_cost_ratio * (1.0 - bulk_discount)
    packaging_rate = project.packaging_cost_ratio
    commission_rate = project.commission_rate
    platform_rate = max(0.0, project.platform_fee_rate - delivery_discount)
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate

    monthly_revenue = monthly_orders * price
    ingredients_m = monthly_revenue * ingredient_rate
    packaging_m = monthly_revenue * packaging_rate
    commission_m = monthly_revenue * commission_rate
    platform_m = monthly_revenue * platform_rate
    monthly_variable = ingredients_m + packaging_m + commission_m + platform_m

    depreciation_m = project.initial_investment / DEPRECIATION_MONTHS
    rent_m = project.monthly_rent
    labor_m = project.monthly_labor_cost
    marketing_m = project.monthly_marketing_cost
    monthly_fixed = rent_m + labor_m + marketing_m + depreciation_m

    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    gross_profit = monthly_revenue - ingredients_m - packaging_m
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    unit_variable = price * variable_rate
    unit_contribution = price - unit_variable
    contribution_margin_rate = unit_contribution / price if price > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = INF

    if unit_contribution > 0 and price > 0:
        bep_monthly_orders = monthly_fixed / unit_contribution
        bep_daily_orders = bep_monthly_orders / DAYS_PER_MONTH
        bep_revenue = bep_monthly_orders * price
    else:
        bep_daily_orders = INF
        bep_revenue = INF

    scenarios: List[Dict[str, float]] = []
    for ratio in SCENARIO_RATIOS:
        volume = orders * ratio
        revenue = volume * DAYS_PER_MONTH * price
        cost = revenue * variable_rate + monthly_fixed
        scenarios.append(
            {
                "volume_ratio": ratio,
                "order_volume": volume,
                "total_revenue": revenue,
                "total_cost": cost,
                "profit": revenue - cost,
            }
        )

    category_contributions: List[Dict[str, object]] = []
    for name, share in project.categories.items():
        category_contributions.append(
            {
                "category": name,
                "revenue_share": share,
                "monthly_revenue": share * monthly_revenue,
                "monthly_contribution": share * (monthly_revenue - monthly_variable),
                "unit_contribution": unit_contribution,
            }
        )

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "base_item_price": float(prediction_results.get("base_item_price", price)),
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "unit_variable_cost": unit_variable,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_margin_rate,
        "break_even_order_volume": bep_daily_orders,
        "break_even_revenue": bep_revenue,
        "break_even_scenarios": scenarios,
        "fixed_costs": {
            "rent": rent_m,
            "labor": labor_m,
            "marketing": marketing_m,
            "depreciation": depreciation_m,
        },
        "variable_costs": {
            "ingredients": ingredients_m,
            "packaging": packaging_m,
            "commission": commission_m,
            "platform_fee": platform_m,
        },
        "applied_tiers": {
            "bulk_purchase_discount": bulk_discount,
            "delivery_subsidy_discount": delivery_discount,
        },
        "category_contributions": category_contributions,
        "subsidy_rate": float(prediction_results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE)),
        "price_elasticity_coefficient": float(
            prediction_results.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY)
        ),
        "category_influence": float(
            prediction_results.get("category_influence", DEFAULT_CATEGORY_INFLUENCE)
        ),
        "forecast_method": prediction_results.get("forecast_method", ""),
        "volume_curves": prediction_results.get("volume_curves", {}),
    }


def _net_profit_for(project: Project, params: Dict[str, float]) -> float:
    prediction = predict_with_parameters(
        project,
        subsidy_rate=params["subsidy_rate"],
        price_elasticity=params["price_elasticity"],
        category_influence=params["category_influence"],
    )
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project: Project, results: Dict[str, object],
                       ranking: List[Tuple[str, float]]) -> List[str]:
    revenue = float(results.get("monthly_revenue", 0.0))
    candidates: List[Tuple[int, str]] = []
    if revenue > 0:
        if project.ingredient_cost_ratio > 0.36:
            candidates.append((1, (
                f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%}, above the 28-36% benchmark: "
                "renegotiate supplier contracts, tighten portion control and consolidate purchasing.")))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.12:
            candidates.append((2, (
                f"Rent takes {rent_ratio:.1%} of monthly revenue: review the lease or improve sales density.")))
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.25:
            candidates.append((2, (
                f"Labor takes {labor_ratio:.1%} of monthly revenue: align shift schedules with the volume curves.")))
        channel_ratio = project.commission_rate + project.platform_fee_rate
        if channel_ratio > 0.25:
            candidates.append((3, (
                f"Delivery commission and platform fees total {channel_ratio:.1%}: shift part of the volume to direct channels.")))
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > 0.06:
            candidates.append((4, (
                f"Marketing spend is {marketing_ratio:.1%} of revenue: focus promotions on high-conversion categories.")))
    if project.conversion_rate < 0.20:
        candidates.append((2, (
            f"Order conversion rate is {project.conversion_rate:.1%}: improve menu presentation and in-store experience.")))
    payback = float(results.get("payback_period_months", 0.0))
    if payback > 24:
        candidates.append((1, (
            "Payback period exceeds 24 months: reduce initial investment or raise order volume before committing capital.")))
    if ranking:
        top_name, top_swing = ranking[0]
        candidates.append((3, (
            f"Profit is most sensitive to '{top_name}' (swing of {top_swing:,.0f} CNY per month): place it under weekly control.")))

    candidates.sort(key=lambda item: item[0])
    suggestions = [text for _, text in candidates][:5]
    for fallback in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        suggestions.append(fallback)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, object]) -> dict:
    """Rank parameters by their impact on monthly net profit (+/-10% swing) and suggest improvements."""
    params = {
        "subsidy_rate": float(analysis_results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE)),
        "price_elasticity": float(
            analysis_results.get("price_elasticity_coefficient", DEFAULT_PRICE_ELASTICITY)
        ),
        "category_influence": float(
            analysis_results.get("category_influence", DEFAULT_CATEGORY_INFLUENCE)
        ),
    }
    swings: List[Tuple[str, float]] = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(project, name))
        low = _net_profit_for(project.copy_with(**{name: base_value * 0.9}), params)
        high = _net_profit_for(project.copy_with(**{name: base_value * 1.1}), params)
        swing = abs(high - low)
        if math.isnan(swing):
            swing = 0.0
        swings.append((name, swing))
    ranking = sorted(swings, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


__all__ = [
    "analyze_costs_and_profits",
    "perform_sensitivity_analysis",
    "select_tier_discount",
    "BULK_PURCHASE_TIERS",
    "DELIVERY_SUBSIDY_TIERS",
    "compare_with_benchmarks",
]
