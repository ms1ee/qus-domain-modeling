"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
# (monthly order threshold, ingredient discount for bulk purchasing)
INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((0.0, 0.0), (3000.0, 0.03), (6000.0, 0.05))
DELIVERY_SUBSIDY_THRESHOLD = 9000.0
DELIVERY_SUBSIDY_REBATE = 0.20
PAYBACK_TARGET_MONTHS = 24.0
SENSITIVITY_STEP = 0.10
SENSITIVITY_ZERO_STEP = 0.01

# Factors in the order in which they are entered by the user.
SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)

GENERIC_SUGGESTIONS: Tuple[str, ...] = (
    "Plan staffing around the weekday, weekend and holiday demand curve to avoid idle labor cost.",
    "Adjust the category mix to raise the category match factor and in-store conversion.",
    "Target promotions at the weakest-converting time slots instead of running blanket discounts.",
    "Review the platform subsidy schedule regularly and keep it aligned with off-peak demand.",
)


def _ingredient_discount(monthly_orders: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_TIERS:
        if monthly_orders >= threshold:
            discount = rate
    return discount


def _platform_rebate(monthly_orders: float) -> float:
    return DELIVERY_SUBSIDY_REBATE if monthly_orders >= DELIVERY_SUBSIDY_THRESHOLD else 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly economics: margins, fixed/variable costs, break-even and payback."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    if "customer_unit_price" in prediction_results:
        unit_price = float(prediction_results["customer_unit_price"])
    else:
        unit_price = project.avg_item_price * (1.0 - project.subsidy_rate)

    monthly_orders = daily_orders * DAYS_PER_MONTH
    discount = _ingredient_discount(monthly_orders)
    rebate = _platform_rebate(monthly_orders)

    ingredient_unit = unit_price * project.ingredient_cost_ratio * (1.0 - discount)
    packaging_unit = unit_price * project.packaging_cost_ratio
    commission_unit = unit_price * project.commission_rate
    platform_unit = unit_price * project.platform_fee_rate * (1.0 - rebate)
    variable_unit = ingredient_unit + packaging_unit + commission_unit + platform_unit
    contribution_unit = unit_price - variable_unit

    revenue = monthly_orders * unit_price
    cogs = monthly_orders * (ingredient_unit + packaging_unit)
    gross_profit = revenue - cogs
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    variable_total = monthly_orders * variable_unit
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_items = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    fixed_total = sum(fixed_items.values())

    net_profit = revenue - variable_total - fixed_total
    net_margin = net_profit / revenue if revenue > 0 else 0.0

    if contribution_unit > 0:
        break_even_monthly = fixed_total / contribution_unit
        break_even_daily = break_even_monthly / DAYS_PER_MONTH
    else:
        break_even_monthly = float("inf")
        break_even_daily = float("inf")

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = float("inf")

    if math.isfinite(break_even_daily) and daily_orders > 0:
        safety_margin = (daily_orders - break_even_daily) / daily_orders
    else:
        safety_margin = 0.0

    shares = project.categories
    total_share = sum(max(0.0, v) for v in shares.values()) or 1.0
    category_contribution = {
        cat: contribution_unit * max(0.0, ratio) / total_share for cat, ratio in shares.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "original_avg_item_price": project.avg_item_price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "contribution_per_order": contribution_unit,
        "unit_cost_breakdown": {
            "ingredient": ingredient_unit,
            "packaging": packaging_unit,
            "commission": commission_unit,
            "platform_fee": platform_unit,
        },
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fixed_items,
        "ingredient_discount": discount,
        "delivery_rebate": rebate,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
        "safety_margin": safety_margin,
        "category_contribution": category_contribution,
    }


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []

    net_profit = float(results["net_profit"])
    if net_profit <= 0:
        suggestions.append(
            f"Monthly net profit is negative ({net_profit:,.0f}): reduce fixed costs such as rent "
            "or labor, or raise daily orders through better exposure and conversion."
        )

    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < 0.55:
        suggestions.append(
            f"Gross profit margin is {gross_margin:.1%}; ingredient and packaging costs are high "
            f"(ingredient ratio {project.ingredient_cost_ratio:.1%}). Negotiate bulk purchasing and "
            "tighten portion control."
        )

    payback = float(results["payback_period_months"])
    if not math.isfinite(payback) or payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            "Payback period exceeds the 24-month target: consider lowering the initial investment "
            "or improving unit economics before opening."
        )

    if project.subsidy_rate > 0.08:
        suggestions.append(
            f"Platform subsidy of {project.subsidy_rate:.0%} dilutes unit margin; limit subsidies "
            "to off-peak periods to protect profitability."
        )

    if ranking:
        top_factor = ranking[0][0]
        suggestions.append(
            f"Net profit is most sensitive to '{top_factor}'; set up a weekly monitoring routine for it."
        )

    daily = float(results["predicted_daily_orders"])
    be_daily = float(results["break_even_daily_orders"])
    if math.isfinite(be_daily) and daily < be_daily:
        suggestions.append(
            f"Predicted daily orders ({daily:.1f}) are below break-even ({be_daily:.1f}); "
            "increase exposure or in-store conversion."
        )

    for generic in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if generic not in suggestions:
            suggestions.append(generic)

    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """One-factor-at-a-time sensitivity: +10% change in each factor vs. monthly net profit.

    Returns:
        {"suggestions": [str, ...],
         "sensitivity_analysis": [(factor name, relative impact on net profit), ...]}
        The sensitivity list is sorted by degree of impact (largest first).
    """
    base_net = float(analysis_results["net_profit"])
    scale = max(abs(base_net), 1.0)

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        current = float(getattr(project, factor))
        if current != 0:
            new_value = current * (1.0 + SENSITIVITY_STEP)
        else:
            new_value = SENSITIVITY_ZERO_STEP
        variant = project.copy_with(**{factor: new_value})
        variant_results = analyze_costs_and_profits(variant, predict_daily_orders(variant))
        impact = (float(variant_results["net_profit"]) - base_net) / scale
        impacts.append((factor, float(impact)))

    ranking = sorted(impacts, key=lambda item: abs(item[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
