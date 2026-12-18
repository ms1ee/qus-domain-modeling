"""Cost structure, contribution margin, break-even, and sensitivity/suggestion analysis."""
from __future__ import annotations

import copy
import math
from typing import Dict, List, Tuple

from ..core.constants import (
    BENCHMARKS,
    CATEGORY_PRICE_INDEX,
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_FEE_REDUCTION,
    DELIVERY_SUBSIDY_ORDER_THRESHOLD,
    DEPRECIATION_MONTHS,
    EQUIPMENT_SHARE_OF_INVESTMENT,
    SENSITIVITY_STEP,
    TIERED_INGREDIENT_DISCOUNTS,
)
from .prediction_engine import predict_daily_orders

SENSITIVITY_FACTORS = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Customer exposure (daily traffic)"),
    ("conversion_rate", "Order conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity"),
    ("category_influence_factor", "Category influence factor"),
)


def _tier_effects(monthly_orders: float) -> Tuple[float, float]:
    """Return (ingredient discount, platform fee multiplier) for the monthly order volume."""
    ingredient_discount = 0.0
    for threshold, discount in TIERED_INGREDIENT_DISCOUNTS:
        if monthly_orders >= threshold:
            ingredient_discount = discount
    fee_multiplier = (
        1.0 - DELIVERY_SUBSIDY_FEE_REDUCTION
        if monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD
        else 1.0
    )
    return ingredient_discount, fee_multiplier


def _category_price_index(name: str) -> float:
    lower = str(name).lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lower:
            return index
    return 1.0


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Analyse costs, margins, profit, payback and break-even for a forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["customer_unit_price"])
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ingredient_discount, fee_multiplier = _tier_effects(monthly_orders)
    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate) * fee_multiplier
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    unit_cogs = price * (ingredient_ratio + packaging_ratio)
    unit_variable = price * variable_ratio
    contribution_per_order = price - unit_variable
    contribution_ratio = _safe_ratio(contribution_per_order, price)

    monthly_revenue = monthly_orders * price
    monthly_gross_profit = monthly_revenue - monthly_orders * unit_cogs
    gross_profit_margin = _safe_ratio(monthly_gross_profit, monthly_revenue)

    depreciation = float(project.initial_investment) * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    fixed_costs = rent + labor + marketing + depreciation

    net_profit = monthly_orders * contribution_per_order - fixed_costs

    investment = float(project.initial_investment)
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even_daily = fixed_costs / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = float("inf")
    if math.isfinite(break_even_daily) and daily_orders > 0:
        safety_margin = (daily_orders - break_even_daily) / daily_orders
    else:
        safety_margin = -1.0

    category_contribution = {}
    for name in project.categories:
        cat_price = price * _category_price_index(name)
        category_contribution[name] = cat_price * (1.0 - variable_ratio)

    result = dict(prediction_results)
    result.update({
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross_profit,
        "monthly_fixed_costs": fixed_costs,
        "monthly_depreciation": depreciation,
        "variable_cost_per_order": unit_variable,
        "contribution_margin_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even_daily,
        "safety_margin": safety_margin,
        "ingredient_discount": ingredient_discount,
        "platform_fee_multiplier": fee_multiplier,
        "cost_ratios": {
            "ingredient": ingredient_ratio,
            "packaging": packaging_ratio,
            "commission": commission_ratio,
            "platform_fee": platform_ratio,
            "rent_to_revenue": _safe_ratio(rent, monthly_revenue),
            "labor_to_revenue": _safe_ratio(labor, monthly_revenue),
            "marketing_to_revenue": _safe_ratio(marketing, monthly_revenue),
            "channel_cost": commission_ratio + platform_ratio,
        },
        "fixed_cost_items": {
            "rent": rent,
            "equipment_depreciation": depreciation,
            "core_labor": labor,
            "marketing": marketing,
        },
        "category_unit_contribution": category_contribution,
    })
    return result


def _evaluate(project) -> dict:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by impact on monthly net profit of a +10% change, and suggest improvements."""
    baseline = float(analysis_results["net_profit"])
    ranking: List[Tuple[str, float]] = []
    for attr, label in SENSITIVITY_FACTORS:
        base_value = getattr(project, attr, None)
        if base_value is None:
            continue
        perturbed = copy.deepcopy(project)
        setattr(perturbed, attr, float(base_value) * (1.0 + SENSITIVITY_STEP))
        evaluated = _evaluate(perturbed)
        impact = abs(float(evaluated["net_profit"]) - baseline)
        ranking.append((label, float(impact)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    flagged: List[str] = []
    ratios = results["cost_ratios"]

    gpm = float(results["gross_profit_margin"])
    low, _ = BENCHMARKS["gross_profit_margin"]
    if gpm < low:
        flagged.append(
            f"Gross profit margin is {gpm:.1%}, below the {low:.0%} benchmark: renegotiate "
            "ingredient supply, cut waste and use bulk-purchase tiers to lower ingredient cost."
        )

    _, high = BENCHMARKS["rent_to_revenue"]
    if ratios["rent_to_revenue"] > high:
        flagged.append(
            f"Rent takes {ratios['rent_to_revenue']:.1%} of revenue (benchmark <= {high:.0%}): "
            "review the lease, seek rent reductions or relocate to a lower-cost unit."
        )

    _, high = BENCHMARKS["labor_to_revenue"]
    if ratios["labor_to_revenue"] > high:
        flagged.append(
            f"Labor takes {ratios['labor_to_revenue']:.1%} of revenue (benchmark <= {high:.0%}): "
            "optimise staffing rosters against the weekday and weekend order curves."
        )

    _, high = BENCHMARKS["channel_cost_ratio"]
    if ratios["channel_cost"] > high:
        flagged.append(
            f"Commission and platform fees total {ratios['channel_cost']:.1%} of price "
            f"(benchmark <= {high:.0%}): grow direct in-store sales and negotiate platform rates."
        )

    _, high = BENCHMARKS["payback_months"]
    payback = float(results["payback_period_months"])
    if not math.isfinite(payback):
        flagged.append(
            "The store does not pay back at current parameters: revisit pricing, cost "
            "structure and traffic assumptions before committing the investment."
        )
    elif payback > high:
        flagged.append(
            f"Payback period is {payback:.1f} months (benchmark <= {high:.0f}): reduce the "
            "initial investment or raise contribution per order."
        )

    if float(results["safety_margin"]) < 0.20:
        flagged.append(
            "Safety margin over break-even is below 20%: a small drop in orders would make the "
            "store loss-making, so build demand buffers through promotions and retention."
        )

    low, _ = BENCHMARKS["conversion_rate"]
    if float(project.conversion_rate) < low:
        flagged.append(
            f"Order conversion rate {project.conversion_rate:.0%} is below the {low:.0%} benchmark: "
            "improve menu presentation, delivery photos and ratings to lift conversion."
        )

    if float(results["category_match"]) < 1.0:
        flagged.append(
            "The category mix is concentrated, limiting in-store conversion: add complementary "
            "categories to broaden customer appeal."
        )

    if ranking:
        top_label, top_value = ranking[0]
        flagged.append(
            f"Most sensitive factor is '{top_label}' (+10% moves monthly net profit by "
            f"{top_value:,.0f}): prioritise monitoring and control of this factor."
        )

    pool = [
        "Introduce weekday combo bundles to lift weekday orders, which sit below the weekly average.",
        "Schedule weekend and holiday promotions to exploit the higher order curves.",
        "Push orders past delivery-subsidy and ingredient-bulk tier thresholds to unlock lower unit costs.",
        "Review the order-conversion funnel monthly against industry benchmarks.",
    ]

    selected = flagged[:5]
    for item in pool:
        if len(selected) >= 3:
            break
        selected.append(item)
    return selected[:5]
