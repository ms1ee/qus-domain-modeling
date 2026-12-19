"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Dict, List, Tuple

from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE = 0.6          # share of initial investment that is depreciable equipment
DEPRECIATION_MONTHS = 60       # 5-year straight-line depreciation
NOT_PAID_BACK = -1.0           # sentinel for "no payback" / "no break-even"

# Tiered cost structures: (monthly order threshold, multiplier)
INGREDIENT_BULK_TIERS = ((0.0, 1.00), (3000.0, 0.97), (6000.0, 0.94), (9000.0, 0.92))
DELIVERY_SUBSIDY_TIERS = ((0.0, 1.00), (4000.0, 0.90), (8000.0, 0.80))

SENSITIVITY_STEP = 0.10
SENSITIVE_FACTORS = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
MAX_SUGGESTIONS = 5


def _tier_multiplier(monthly_orders: float, tiers) -> float:
    multiplier = tiers[0][1]
    for threshold, value in tiers:
        if monthly_orders >= threshold:
            multiplier = value
    return multiplier


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Compute unit economics, monthly P&L, payback and break-even.

    "avg_item_price" in the result is the list price; "customer_unit_price" is
    the subsidized price actually paid by customers.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    monthly_orders = daily_orders * DAYS_PER_MONTH
    list_price = float(project.avg_item_price)
    subsidy = float(prediction_results.get("platform_subsidy_rate", project.platform_subsidy_rate))
    customer_price = list_price * (1.0 - subsidy)

    ingredient_tier = _tier_multiplier(monthly_orders, INGREDIENT_BULK_TIERS)
    commission_tier = _tier_multiplier(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_unit = list_price * float(project.ingredient_cost_ratio) * ingredient_tier
    packaging_unit = list_price * float(project.packaging_cost_ratio)
    commission_unit = customer_price * float(project.commission_rate) * commission_tier
    platform_unit = customer_price * float(project.platform_fee_rate)

    variable_breakdown = {
        "ingredients": ingredient_unit,
        "packaging": packaging_unit,
        "commission": commission_unit,
        "platform_fee": platform_unit,
    }
    variable_per_order = sum(variable_breakdown.values())
    contribution_per_order = customer_price - variable_per_order
    cogs_per_order = ingredient_unit + packaging_unit

    monthly_revenue = monthly_orders * customer_price
    monthly_cogs = monthly_orders * cogs_per_order
    monthly_gross_profit = monthly_revenue - monthly_cogs
    gross_profit_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    depreciation = float(project.initial_investment) * EQUIPMENT_SHARE / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "core_labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "equipment_depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_breakdown.values())
    monthly_variable = monthly_orders * variable_per_order

    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    cash_profit = net_profit + depreciation
    initial = float(project.initial_investment)
    if initial <= 0:
        payback = 0.0
    elif cash_profit > 0:
        payback = initial / cash_profit
    else:
        payback = NOT_PAID_BACK

    if contribution_per_order > 0:
        break_even_daily = monthly_fixed / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_daily = NOT_PAID_BACK

    contribution_rate = contribution_per_order / customer_price if customer_price > 0 else 0.0

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": list_price,
        "customer_unit_price": customer_price,
        "gross_profit_margin": float(gross_profit_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "monthly_orders": float(monthly_orders),
        "monthly_revenue": float(monthly_revenue),
        "monthly_gross_profit": float(monthly_gross_profit),
        "monthly_variable_cost": float(monthly_variable),
        "monthly_fixed_cost": float(monthly_fixed),
        "fixed_cost_breakdown": {k: float(v) for k, v in fixed_breakdown.items()},
        "variable_cost_per_order": {k: float(v) for k, v in variable_breakdown.items()},
        "variable_cost_per_order_total": float(variable_per_order),
        "contribution_margin_per_order": float(contribution_per_order),
        "contribution_margin_rate": float(contribution_rate),
        "break_even_daily_orders": float(break_even_daily),
        "depreciation_monthly": float(depreciation),
        "cash_profit_monthly": float(cash_profit),
        "ingredient_tier_multiplier": float(ingredient_tier),
        "commission_tier_multiplier": float(commission_tier),
    }


def _net_profit_for(project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project, analysis: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    issues: List[Tuple[float, str]] = []
    revenue = float(analysis.get("monthly_revenue", 0.0))

    if revenue > 0:
        checks = [
            (float(project.ingredient_cost_ratio), 0.35,
             "Ingredient cost ratio {v:.1%} exceeds the 35% benchmark: renegotiate supplier prices, tighten portioning and cut waste."),
            (float(project.packaging_cost_ratio), 0.06,
             "Packaging cost ratio {v:.1%} exceeds the 6% benchmark: switch to lower-cost packaging or bundle packaging orders."),
            (float(project.monthly_labor_cost) / revenue, 0.30,
             "Labor cost is {v:.1%} of revenue (benchmark 30%): optimize shift scheduling and cross-train core staff."),
            (float(project.monthly_rent) / revenue, 0.15,
             "Rent is {v:.1%} of revenue (benchmark 15%): review lease terms or consider a lower-cost location."),
            (float(project.monthly_marketing_cost) / revenue, 0.08,
             "Marketing spend is {v:.1%} of revenue (benchmark 8%): focus promotions on high-margin items."),
            (float(project.commission_rate) + float(project.platform_fee_rate), 0.25,
             "Platform commissions and fees total {v:.1%} (benchmark 25%): grow private-domain ordering channels."),
        ]
        for value, limit, text in checks:
            if value > limit:
                issues.append((value / limit, text.format(v=value)))

    conversion = float(project.conversion_rate)
    if conversion < 0.20:
        issues.append((0.20 / max(conversion, 1e-6),
                       f"Order conversion {conversion:.1%} is below the 20% benchmark: improve menu presentation, pricing and promotion."))

    payback = float(analysis.get("payback_period_months", NOT_PAID_BACK))
    if payback < 0:
        issues.append((3.0, "Investment is not recovered under current assumptions: review pricing, cost base and traffic assumptions."))
    elif payback > 24:
        issues.append((payback / 24.0,
                       f"Payback period of {payback:.1f} months exceeds 24 months: reduce upfront and fixed costs or raise volume."))

    break_even = float(analysis.get("break_even_daily_orders", NOT_PAID_BACK))
    predicted = float(analysis.get("predicted_daily_orders", 0.0))
    if break_even > 0 and predicted > 0 and break_even / predicted > 0.8:
        issues.append((break_even / predicted / 0.8,
                       f"Break-even volume of {break_even:.1f} orders/day is {break_even / predicted:.0%} of the forecast: widen the safety margin with traffic or ticket size."))

    ranked = sorted(issues, key=lambda item: item[0], reverse=True)
    limit = min(MAX_SUGGESTIONS, len(ranked))
    suggestions = [text for _, text in ranked[:limit]]
    if not suggestions:
        suggestions.append("All key metrics are within benchmark ranges: keep the current operating model and review monthly.")
    if ranking:
        top_name, top_impact = ranking[0]
        suggestions.append(
            f"Sensitivity note: {top_name} is the most influential factor (net profit change {top_impact:+,.2f} CNY per +/-10% move)."
        )
    return suggestions


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank factors by impact on monthly net profit and suggest improvements.

    Each factor is moved by +10% and -10%; the impact is the net profit
    difference between the two scenarios (CNY per month).
    """
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVE_FACTORS:
        base_value = float(getattr(project, factor))
        up_project = dataclasses.replace(project, **{factor: base_value * (1.0 + SENSITIVITY_STEP)})
        down_project = dataclasses.replace(project, **{factor: base_value * (1.0 - SENSITIVITY_STEP)})
        impact = _net_profit_for(up_project) - _net_profit_for(down_project)
        ranking.append((factor, round(float(impact), 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
