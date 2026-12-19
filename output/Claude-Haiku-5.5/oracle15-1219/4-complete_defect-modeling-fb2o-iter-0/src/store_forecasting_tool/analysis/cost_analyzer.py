"""Cost structure, contribution margin, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import DEPRECIATION_YEARS, Project
from .prediction_engine import get_category_price_factor, predict_daily_orders

INFINITE = float("inf")

# (monthly revenue threshold, ingredient discount rate) for bulk purchasing
INGREDIENT_TIER_RULES: Sequence[Tuple[float, float]] = (
    (0.0, 0.0),
    (100000.0, 0.03),
    (200000.0, 0.05),
)
COMMISSION_TIER_THRESHOLD = 150000.0
COMMISSION_TIER_REDUCTION = 0.10
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 3000.0
DELIVERY_SUBSIDY_FEE_REBATE = 0.20

SENSITIVITY_SHIFT = 0.10
SENSITIVITY_FACTORS = (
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
    "price_elasticity",
    "category_influence_factor",
)

BENCHMARK_GROSS_MARGIN = 0.60
BENCHMARK_RENT_RATIO = 0.15
BENCHMARK_LABOR_RATIO = 0.25
BENCHMARK_PAYBACK_MONTHS = 36.0


def _tier_rate(value: float, tiers: Sequence[Tuple[float, float]]) -> float:
    rate = 0.0
    for threshold, tier_rate in tiers:
        if value >= threshold:
            rate = tier_rate
    return rate


def _payback_months(investment: float, monthly_cash_flow: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_cash_flow <= 0:
        return INFINITE
    return investment / monthly_cash_flow


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly revenue, fixed/variable costs, profit, payback and break-even.

    All monetary values are monthly CNY except ``payback_period_months``.
    A store that never pays back returns ``float('inf')`` (never None).
    """
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("effective_unit_price", project.avg_item_price))
    days = float(project.operating_days)

    monthly_orders = orders * days
    revenue = monthly_orders * price
    tiers_applied: List[str] = []

    ingredient_discount = _tier_rate(revenue, INGREDIENT_TIER_RULES)
    if ingredient_discount > 0:
        tiers_applied.append(f"ingredient bulk discount {ingredient_discount:.0%}")
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - ingredient_discount)

    commission_rate = project.commission_rate
    if revenue >= COMMISSION_TIER_THRESHOLD:
        commission_rate *= 1.0 - COMMISSION_TIER_REDUCTION
        tiers_applied.append(f"commission tier reduction {COMMISSION_TIER_REDUCTION:.0%}")

    platform_rate = project.platform_fee_rate
    if monthly_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD:
        platform_rate *= 1.0 - DELIVERY_SUBSIDY_FEE_REBATE
        tiers_applied.append(f"delivery subsidy fee rebate {DELIVERY_SUBSIDY_FEE_REBATE:.0%}")

    packaging_rate = project.packaging_cost_ratio
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate

    ingredient_cost = revenue * ingredient_rate
    packaging_cost = revenue * packaging_rate
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_rate
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_cost

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    depreciation = project.initial_investment / (DEPRECIATION_YEARS * 12)
    fixed_costs = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    fixed_total = sum(fixed_costs.values())

    net_profit = revenue - variable_total - fixed_total
    cash_flow = net_profit + depreciation
    payback = _payback_months(project.initial_investment, cash_flow)

    contribution_ratio = 1.0 - variable_rate
    unit_contribution = price * contribution_ratio
    if days > 0 and unit_contribution > 0:
        break_even_orders = fixed_total / (days * unit_contribution)
    else:
        break_even_orders = INFINITE
    if contribution_ratio > 0:
        break_even_revenue = fixed_total / contribution_ratio
    else:
        break_even_revenue = INFINITE

    category_contribution = {
        name: float(price * get_category_price_factor(name) * contribution_ratio)
        for name in project.categories
    }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "operating_days": days,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_discount_rate": ingredient_discount,
        "variable_cost_rate": variable_rate,
        "variable_cost_per_order": price * variable_rate,
        "monthly_fixed_costs": fixed_total,
        "monthly_variable_costs": variable_total,
        "cost_breakdown": {
            "fixed": {key: float(value) for key, value in fixed_costs.items()},
            "variable": {
                "ingredients": float(ingredient_cost),
                "packaging": float(packaging_cost),
                "commission": float(commission_cost),
                "platform_fee": float(platform_cost),
            },
        },
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "monthly_cash_flow": cash_flow,
        "payback_period_months": payback,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even_orders,
        "break_even_revenue": break_even_revenue,
        "category_unit_contribution": category_contribution,
        "subsidy_rate": project.subsidy_rate,
        "tiers_applied": tiers_applied,
    }


def _net_profit_with(project: Project, factor: str, value: float) -> float:
    changed = project.copy_with(**{factor: value})
    prediction = predict_daily_orders(changed)
    return float(analyze_costs_and_profits(changed, prediction)["net_profit"])


def _build_suggestions(project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", INFINITE))
    gross = float(results.get("gross_profit_margin", 0.0))
    break_even = float(results.get("break_even_daily_orders", INFINITE))
    predicted = float(results.get("predicted_daily_orders", 0.0))

    if net <= 0:
        suggestions.append(
            "Monthly net profit is negative under current assumptions: reduce fixed costs "
            "(rent, labor, marketing) or raise order volume and unit price."
        )
    if not math.isfinite(payback):
        suggestions.append("The store never pays back the initial investment under current assumptions.")
    elif payback > BENCHMARK_PAYBACK_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {BENCHMARK_PAYBACK_MONTHS:.0f}-month "
            "benchmark; consider reducing the initial investment."
        )
    if gross < BENCHMARK_GROSS_MARGIN:
        suggestions.append(
            f"Gross profit margin {gross:.1%} is below the {BENCHMARK_GROSS_MARGIN:.0%} benchmark; "
            "tighten ingredient and packaging costs or negotiate bulk discounts."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        if rent_ratio > BENCHMARK_RENT_RATIO:
            suggestions.append(
                f"Rent accounts for {rent_ratio:.1%} of revenue (benchmark <= {BENCHMARK_RENT_RATIO:.0%}); "
                "renegotiate the lease or improve sales density."
            )
        if labor_ratio > BENCHMARK_LABOR_RATIO:
            suggestions.append(
                f"Labor cost accounts for {labor_ratio:.1%} of revenue (benchmark <= {BENCHMARK_LABOR_RATIO:.0%}); "
                "optimize scheduling for peak periods."
            )
    if math.isfinite(break_even) and predicted < break_even:
        suggestions.append(
            f"Predicted daily orders ({predicted:.0f}) are below the break-even volume ({break_even:.0f})."
        )
    if project.subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy of {project.subsidy_rate:.0%} may erode margins; limit subsidy campaigns."
        )
    if project.commission_rate > 0.20:
        suggestions.append(
            f"Platform commission of {project.commission_rate:.0%} is above typical levels; negotiate terms."
        )
    if ranking:
        top_name, top_swing = ranking[0]
        suggestions.append(
            f"Most sensitive driver: {top_name} (net profit swing {top_swing:,.0f} CNY/month for a "
            f"{SENSITIVITY_SHIFT:.0%} change); manage it closely."
        )
    if not suggestions:
        suggestions.append(
            "All key indicators meet benchmark thresholds; proceed and monitor monthly results."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank parameters by the net profit swing caused by a +/-10% change.

    Returns ``sensitivity_analysis``: list of (factor name, swing) pairs sorted
    from the most to the least influential, and ``suggestions``: list of advice.
    """
    swings: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        high = _net_profit_with(project, factor, base_value * (1.0 + SENSITIVITY_SHIFT))
        low = _net_profit_with(project, factor, base_value * (1.0 - SENSITIVITY_SHIFT))
        swings.append((factor, float(abs(high - low))))

    ranking = sorted(swings, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"sensitivity_analysis": ranking, "suggestions": suggestions}
