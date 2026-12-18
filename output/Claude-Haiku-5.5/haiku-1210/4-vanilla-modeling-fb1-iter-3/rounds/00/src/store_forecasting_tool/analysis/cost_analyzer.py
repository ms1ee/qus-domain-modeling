"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import DEPRECIATION_MONTHS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30


@dataclass(frozen=True)
class TieredCostRule:
    threshold_quantity: int
    discount_rate: float
    description: str


INGREDIENT_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(6000, 0.08, "Bulk ingredient purchasing: 8% off at >= 6000 monthly orders"),
    TieredCostRule(3000, 0.04, "Bulk ingredient purchasing: 4% off at >= 3000 monthly orders"),
)
DELIVERY_SUBSIDY_TIERS: Tuple[TieredCostRule, ...] = (
    TieredCostRule(4500, 0.20, "Delivery subsidy: platform fee cut 20% at >= 4500 monthly orders"),
)

SENSITIVITY_FACTORS: Tuple[str, ...] = (
    "avg_item_price", "daily_customers", "conversion_rate", "subsidy_rate", "price_elasticity",
    "ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate",
    "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
)
PERTURBATION = 0.10


def _tier_discount(rules: Sequence[TieredCostRule], quantity: float) -> float:
    for rule in sorted(rules, key=lambda r: r.threshold_quantity, reverse=True):
        if quantity >= rule.threshold_quantity:
            return rule.discount_rate
    return 0.0


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _evaluate(project, prediction_results: Dict[str, object]) -> Dict[str, object]:
    price = float(project.avg_item_price)
    daily = float(prediction_results["predicted_daily_orders"])
    customer_price = float(prediction_results.get("customer_unit_price", price))
    monthly_orders = daily * DAYS_PER_MONTH

    ingredient_discount = _tier_discount(INGREDIENT_TIERS, monthly_orders)
    delivery_discount = _tier_discount(DELIVERY_SUBSIDY_TIERS, monthly_orders)

    ingredient_per_order = price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_per_order = price * project.packaging_cost_ratio
    commission_per_order = price * project.commission_rate
    platform_per_order = price * project.platform_fee_rate * (1.0 - delivery_discount)

    cogs_per_order = ingredient_per_order + packaging_per_order
    variable_per_order = cogs_per_order + commission_per_order + platform_per_order
    contribution_per_order = price - variable_per_order

    monthly_revenue = monthly_orders * price
    monthly_cogs = monthly_orders * cogs_per_order
    monthly_variable = monthly_orders * variable_per_order
    monthly_contribution = monthly_revenue - monthly_variable

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": float(depreciation),
    }
    monthly_fixed = sum(fixed_breakdown.values())

    net_profit = monthly_contribution - monthly_fixed
    gross_profit_margin = _safe_div(monthly_revenue - monthly_cogs, monthly_revenue) * 100.0
    contribution_margin_rate = _safe_div(contribution_per_order, price) * 100.0

    if net_profit > 0:
        payback = project.initial_investment / net_profit if project.initial_investment > 0 else 0.0
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed / (contribution_per_order * DAYS_PER_MONTH)
        break_even_revenue = break_even_daily * DAYS_PER_MONTH * price
    else:
        break_even_daily = float("inf")
        break_even_revenue = float("inf")

    return {
        "predicted_daily_orders": daily,
        "avg_item_price": price,
        "customer_unit_price": customer_price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_cogs": monthly_cogs,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_contribution": monthly_contribution,
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_per_order": variable_per_order,
        "cost_per_order_breakdown": {
            "ingredients": ingredient_per_order,
            "packaging": packaging_per_order,
            "commission": commission_per_order,
            "platform_fee": platform_per_order,
        },
        "contribution_per_order": contribution_per_order,
        "contribution_margin_rate": contribution_margin_rate,
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue": break_even_revenue,
        "ingredient_discount": ingredient_discount,
        "delivery_discount": delivery_discount,
        "initial_investment": float(project.initial_investment),
        "cost_classification": {
            "fixed": ["rent", "equipment_depreciation", "core_labor", "marketing"],
            "variable": ["ingredients", "packaging", "commission", "platform_fee"],
        },
    }


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Compute unit economics, monthly profit, payback and break-even.

    No value is None; a store that never pays back reports payback_period_months = inf.
    """
    return _evaluate(project, prediction_results)


def _net_profit_of(project) -> float:
    prediction = predict_daily_orders(project)
    return float(_evaluate(project, prediction)["net_profit"])


def _rank_sensitivity(project) -> List[Tuple[str, float]]:
    ranking: List[Tuple[str, float]] = []
    for field in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, field))
        up = copy.copy(project)
        down = copy.copy(project)
        setattr(up, field, base_value * (1.0 + PERTURBATION))
        setattr(down, field, base_value * (1.0 - PERTURBATION))
        swing = abs(_net_profit_of(up) - _net_profit_of(down))
        if not math.isfinite(swing):
            swing = 0.0
        ranking.append((field, float(swing)))
    ranking.sort(key=lambda item: item[1], reverse=True)
    return ranking


def _build_suggestions(project, analysis: Dict[str, object], ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    price = float(project.avg_item_price)
    revenue = float(analysis.get("monthly_revenue", 0.0))
    gpm = float(analysis.get("gross_profit_margin", 0.0))
    payback = float(analysis.get("payback_period_months", float("inf")))

    if gpm < 65.0:
        suggestions.append(
            f"Food cost control: gross profit margin is {gpm:.1f}%. Renegotiate supplier contracts "
            "and tighten portion control to lower ingredient and packaging costs."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue
        if rent_ratio > 0.12:
            suggestions.append(
                f"Rent burden is {rent_ratio:.1%} of revenue (benchmark about 10%). Negotiate lease terms "
                "or seek a location with better traffic per rent dollar."
            )
        if labor_ratio > 0.22:
            suggestions.append(
                f"Labor cost is {labor_ratio:.1%} of revenue. Optimize shift scheduling by daypart and "
                "cross-train staff to cover peak periods."
            )
        if marketing_ratio > 0.06:
            suggestions.append(
                f"Marketing spend is {marketing_ratio:.1%} of revenue. Shift budget toward high-converting "
                "channels and measure return per campaign."
            )
    channel_ratio = (project.commission_rate + project.platform_fee_rate)
    if channel_ratio > 0.22:
        suggestions.append(
            f"Delivery platform fees total {channel_ratio:.1%} of price. Grow in-store and self-owned "
            "ordering channels to reduce channel dependence."
        )
    if not math.isfinite(payback) or payback > 18:
        suggestions.append(
            "Investment payback is longer than 18 months. Raise average item price or order volume, "
            "or reduce initial investment, to shorten recovery time."
        )
    if project.conversion_rate < 0.30:
        suggestions.append(
            f"In-store conversion is {project.conversion_rate:.1%}, below the 30% benchmark. Refine the "
            "category mix and improve menu presentation at the storefront."
        )

    top_factor = ranking[0][0] if ranking else "avg_item_price"
    generic = [
        "Track weekend and holiday order peaks and schedule staffing and inventory ahead of them.",
        f"Prioritize the most sensitive factor '{top_factor}' in weekly management reviews.",
        "Pilot platform subsidy levels around the price elasticity estimate to balance volume and unit price.",
        "Review category influence factors each quarter to keep the menu mix aligned with demand.",
    ]
    for text in generic:
        if len(suggestions) >= 5:
            break
        suggestions.append(text)
    return suggestions[:5]


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by net-profit impact and generate 3-5 improvement suggestions."""
    ranking = _rank_sensitivity(project)
    if isinstance(analysis_results, dict) and "monthly_revenue" in analysis_results:
        analysis = analysis_results
    else:
        analysis = _evaluate(project, predict_daily_orders(project))
    suggestions = _build_suggestions(project, analysis, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": [(name, float(value)) for name, value in ranking],
    }
