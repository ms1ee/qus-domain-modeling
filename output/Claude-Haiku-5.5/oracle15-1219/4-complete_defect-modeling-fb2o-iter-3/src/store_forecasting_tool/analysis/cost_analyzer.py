"""Cost structure analysis, profit forecasting, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ..core.project_models import DEFAULT_SUBSIDY_RATE
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_STEP = 0.10
GROSS_MARGIN_BENCHMARK = 0.55
RENT_RATIO_BENCHMARK = 0.12
LABOR_RATIO_BENCHMARK = 0.30
PAYBACK_TARGET_MONTHS = 36.0


@dataclass(frozen=True)
class TieredCostRule:
    """A tiered cost rule: a discount applied once a volume threshold is reached."""

    threshold_value: float
    discount_rate: float
    rule_type: str


DEFAULT_TIERED_COST_RULES: Tuple[TieredCostRule, ...] = (
    TieredCostRule(300.0, 0.05, "ingredient_bulk"),
    TieredCostRule(600.0, 0.08, "ingredient_bulk"),
    TieredCostRule(150.0, 0.20, "delivery_subsidy"),
)

SENSITIVITY_FACTORS = (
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


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def applicable_discount(orders: float, rules: Tuple[TieredCostRule, ...], rule_type: str) -> float:
    """Highest discount among rules of the given type whose threshold is reached."""
    best = 0.0
    for rule in rules:
        if rule.rule_type == rule_type and orders >= rule.threshold_value:
            best = max(best, rule.discount_rate)
    return best


def analyze_costs_and_profits(project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze unit economics, fixed/variable costs, profit, payback and break-even."""
    orders = max(0.0, float(prediction_results.get("predicted_daily_orders", 0.0)))
    base_price = float(project.avg_item_price)
    subsidy_rate = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    revenue_per_order = base_price * (1.0 - subsidy_rate)

    ingredient_discount = applicable_discount(orders, DEFAULT_TIERED_COST_RULES, "ingredient_bulk")
    delivery_discount = applicable_discount(orders, DEFAULT_TIERED_COST_RULES, "delivery_subsidy")

    ingredient_per_order = base_price * float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_per_order = base_price * float(project.packaging_cost_ratio)
    commission_per_order = revenue_per_order * float(project.commission_rate)
    platform_per_order = revenue_per_order * float(project.platform_fee_rate) * (1.0 - delivery_discount)
    variable_per_order = ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    contribution_per_order = revenue_per_order - variable_per_order
    gross_profit_per_order = revenue_per_order - ingredient_per_order - packaging_per_order

    gross_profit_margin = _safe_ratio(gross_profit_per_order, revenue_per_order)
    contribution_margin_ratio = _safe_ratio(contribution_per_order, revenue_per_order)

    daily_revenue = orders * revenue_per_order
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    monthly_variable_cost = orders * variable_per_order * DAYS_PER_MONTH

    initial_investment = float(project.initial_investment)
    monthly_depreciation = initial_investment / DEPRECIATION_MONTHS
    monthly_rent = float(project.monthly_rent)
    monthly_labor = float(project.monthly_labor_cost)
    monthly_marketing = float(project.monthly_marketing_cost)
    monthly_fixed_cost = monthly_rent + monthly_labor + monthly_marketing + monthly_depreciation
    daily_fixed_cost = monthly_fixed_cost / DAYS_PER_MONTH

    monthly_contribution = orders * contribution_per_order * DAYS_PER_MONTH
    net_profit = monthly_contribution - monthly_fixed_cost
    monthly_cash_flow = net_profit + monthly_depreciation

    if initial_investment <= 0:
        payback_months = 0.0
    elif monthly_cash_flow > 0:
        payback_months = initial_investment / monthly_cash_flow
    else:
        payback_months = math.inf

    if contribution_per_order > 0:
        break_even_orders = daily_fixed_cost / contribution_per_order
    else:
        break_even_orders = math.inf
    if math.isfinite(break_even_orders):
        break_even_revenue_daily = break_even_orders * revenue_per_order
    else:
        break_even_revenue_daily = math.inf

    cost_structure: List[Dict[str, Any]] = [
        {"name": "Rent", "cost_type": "fixed", "expense_category": "rent", "monthly_amount": monthly_rent},
        {
            "name": "Equipment depreciation",
            "cost_type": "fixed",
            "expense_category": "depreciation",
            "monthly_amount": monthly_depreciation,
        },
        {
            "name": "Core personnel salaries",
            "cost_type": "fixed",
            "expense_category": "personnel",
            "monthly_amount": monthly_labor,
        },
        {
            "name": "Promotional expenses",
            "cost_type": "fixed",
            "expense_category": "promotion",
            "monthly_amount": monthly_marketing,
        },
        {
            "name": "Ingredients",
            "cost_type": "variable",
            "expense_category": "ingredients",
            "monthly_amount": orders * ingredient_per_order * DAYS_PER_MONTH,
        },
        {
            "name": "Packaging",
            "cost_type": "variable",
            "expense_category": "packaging",
            "monthly_amount": orders * packaging_per_order * DAYS_PER_MONTH,
        },
        {
            "name": "Commissions",
            "cost_type": "variable",
            "expense_category": "commission",
            "monthly_amount": orders * commission_per_order * DAYS_PER_MONTH,
        },
        {
            "name": "Platform fees",
            "cost_type": "variable",
            "expense_category": "platform_fee",
            "monthly_amount": orders * platform_per_order * DAYS_PER_MONTH,
        },
    ]

    daily_contribution = orders * contribution_per_order
    category_contributions: Dict[str, Dict[str, float]] = {}
    total_share = sum(float(v) for v in project.categories.values()) or 1.0
    for category, ratio in project.categories.items():
        share = float(ratio) / total_share
        category_contributions[category] = {
            "share": share,
            "unit_contribution": contribution_per_order,
            "daily_contribution": daily_contribution * share,
            "contribution_margin_ratio": contribution_margin_ratio,
        }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": revenue_per_order,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "base_item_price": base_price,
        "revenue_per_order": revenue_per_order,
        "ingredient_cost_per_order": ingredient_per_order,
        "packaging_cost_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_fee_per_order": platform_per_order,
        "variable_cost_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "gross_profit_per_order": gross_profit_per_order,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_fixed_cost": monthly_fixed_cost,
        "monthly_depreciation": monthly_depreciation,
        "daily_fixed_cost": daily_fixed_cost,
        "daily_contribution": daily_contribution,
        "monthly_cash_flow": monthly_cash_flow,
        "break_even_orders_daily": break_even_orders,
        "break_even_revenue_daily": break_even_revenue_daily,
        "tier_discounts": {
            "ingredient_bulk": ingredient_discount,
            "delivery_subsidy": delivery_discount,
        },
        "cost_structure": cost_structure,
        "category_contributions": category_contributions,
    }


def _net_profit_with_change(project, field: str, multiplier: float) -> float:
    variant = project.copy()
    current = getattr(variant, field)
    setattr(variant, field, float(current) * multiplier)
    prediction = predict_daily_orders(variant)
    return float(analyze_costs_and_profits(variant, prediction)["net_profit"])


def _build_suggestions(project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net = float(results["net_profit"])
    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f}); the store is loss-making under current parameters."
        )
    else:
        suggestions.append(f"Monthly net profit is positive ({net:,.0f}).")

    payback = float(results["payback_period_months"])
    if not math.isfinite(payback):
        suggestions.append(
            "The store never pays back its initial investment under current assumptions; "
            "raise order volume or unit price, or reduce fixed costs."
        )
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month target."
        )

    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin of {gross_margin:.1%} is below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark; "
            "review ingredient and packaging costs or supplier pricing."
        )

    monthly_revenue = float(results["monthly_revenue"])
    if monthly_revenue > 0:
        rent_ratio = float(project.monthly_rent) / monthly_revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            suggestions.append(
                f"Rent accounts for {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}); "
                "consider renegotiating the lease."
            )
        labor_ratio = float(project.monthly_labor_cost) / monthly_revenue
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            suggestions.append(
                f"Labor cost accounts for {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}); "
                "review staffing levels and scheduling."
            )

    break_even = float(results["break_even_orders_daily"])
    predicted = float(results["predicted_daily_orders"])
    if math.isfinite(break_even):
        if predicted < break_even:
            suggestions.append(
                f"Predicted daily orders ({predicted:.1f}) are below the break-even level "
                f"({break_even:.1f}); increase traffic or conversion."
            )
        else:
            suggestions.append(
                f"Predicted daily orders ({predicted:.1f}) exceed the break-even level ({break_even:.1f})."
            )

    if ranking:
        top_name, top_value = ranking[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} (a +{SENSITIVITY_STEP:.0%} change moves monthly net profit by "
            f"{top_value:,.2f}); prioritize managing it."
        )

    if len(suggestions) == 1 and net >= 0:
        suggestions.append("Operating metrics are within benchmark ranges.")
    return suggestions


def perform_sensitivity_analysis(project, analysis_results: Dict[str, Any]) -> dict:
    """Rank parameters by their effect on monthly net profit for a +10% change.

    Returns a dict with:
      - "sensitivity_analysis": list of (factor name, float) pairs, sorted by absolute impact
      - "suggestions": list of str
    """
    ranking_pairs: List[Tuple[str, float]] = []
    for field in SENSITIVITY_FACTORS:
        if not hasattr(project, field):
            continue
        base_value = getattr(project, field)
        if not base_value:
            ranking_pairs.append((field, 0.0))
            continue
        base_net = float(analysis_results["net_profit"])
        changed_net = _net_profit_with_change(project, field, 1.0 + SENSITIVITY_STEP)
        ranking_pairs.append((field, round(changed_net - base_net, 2)))

    ranking_pairs.sort(key=lambda pair: abs(pair[1]), reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking_pairs)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking_pairs,
    }
