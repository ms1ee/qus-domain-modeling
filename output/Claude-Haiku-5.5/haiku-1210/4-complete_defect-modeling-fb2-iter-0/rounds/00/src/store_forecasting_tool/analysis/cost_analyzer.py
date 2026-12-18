"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_BENCHMARK_MONTHS = 36.0
GROSS_MARGIN_BENCHMARK = 0.60
SENSITIVITY_STEP = 0.10
BREAK_EVEN_SCENARIO_STEPS = 10

SENSITIVE_FACTORS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


@dataclass(frozen=True)
class TieredCostRule:
    """Volume-based cost discount: applies when daily orders reach ``threshold``."""

    threshold: float
    discount_rate: float
    description: str


INGREDIENT_TIERED_RULES = (
    TieredCostRule(500.0, 0.06, "Bulk purchasing: ingredient cost reduced by 6% at 500+ orders/day"),
    TieredCostRule(300.0, 0.03, "Bulk purchasing: ingredient cost reduced by 3% at 300+ orders/day"),
)

PLATFORM_FEE_TIERED_RULES = (
    TieredCostRule(400.0, 0.02, "Delivery subsidy: platform fee rate reduced by 2 points at 400+ orders/day"),
)


def _tier_discount(rules, daily_orders: float) -> Tuple[float, str]:
    for rule in sorted(rules, key=lambda r: r.threshold, reverse=True):
        if daily_orders >= rule.threshold:
            return rule.discount_rate, rule.description
    return 0.0, ""


def _payback_months(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return math.inf
    return initial_investment / net_profit


def _break_even_daily_orders(unit_contribution: float, monthly_fixed: float) -> float:
    if unit_contribution <= 0:
        return math.inf
    return monthly_fixed / (DAYS_PER_MONTH * unit_contribution)


def _compute_economics(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Compute monthly economics for a given daily order volume and unit price."""
    ingredient_discount, ingredient_desc = _tier_discount(INGREDIENT_TIERED_RULES, daily_orders)
    platform_discount, platform_desc = _tier_discount(PLATFORM_FEE_TIERED_RULES, daily_orders)

    ingredient_rate = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_rate = float(project.packaging_cost_ratio)
    commission_rate = float(project.commission_rate)
    platform_rate = max(0.0, float(project.platform_fee_rate) - platform_discount)
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate

    daily_revenue = daily_orders * unit_price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    gross_profit_margin = 1.0 - ingredient_rate - packaging_rate
    gross_profit = monthly_revenue * gross_profit_margin
    unit_contribution = unit_price * (1.0 - variable_rate)
    contribution_margin_rate = 1.0 - variable_rate
    monthly_variable = monthly_revenue * variable_rate

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    monthly_fixed = rent + labor + marketing + depreciation

    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    cost_items: List[Dict[str, Any]] = [
        {"name": "rent", "expense_type": "occupancy", "cost_behavior": "fixed", "monthly_amount": rent},
        {"name": "equipment_depreciation", "expense_type": "depreciation", "cost_behavior": "fixed", "monthly_amount": depreciation},
        {"name": "core_personnel_salary", "expense_type": "personnel", "cost_behavior": "fixed", "monthly_amount": labor},
        {"name": "promotional_expense", "expense_type": "marketing", "cost_behavior": "fixed", "monthly_amount": marketing},
        {"name": "ingredients", "expense_type": "cost_of_goods", "cost_behavior": "variable", "monthly_amount": monthly_revenue * ingredient_rate},
        {"name": "packaging", "expense_type": "cost_of_goods", "cost_behavior": "variable", "monthly_amount": monthly_revenue * packaging_rate},
        {"name": "commission", "expense_type": "sales_channel", "cost_behavior": "variable", "monthly_amount": monthly_revenue * commission_rate},
        {"name": "platform_fee", "expense_type": "sales_channel", "cost_behavior": "variable", "monthly_amount": monthly_revenue * platform_rate},
    ]

    applied_tiers = [desc for desc in (ingredient_desc, platform_desc) if desc]

    return {
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "ingredient_rate": ingredient_rate,
        "packaging_rate": packaging_rate,
        "commission_rate": commission_rate,
        "platform_fee_rate": platform_rate,
        "variable_cost_rate": variable_rate,
        "unit_contribution": unit_contribution,
        "contribution_margin_rate": contribution_margin_rate,
        "gross_profit_margin": gross_profit_margin,
        "gross_profit": gross_profit,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "net_profit": net_profit,
        "cost_items": cost_items,
        "applied_tiers": applied_tiers,
    }


def _resolve_unit_price(project: Project, prediction_results: Dict[str, Any]) -> float:
    if "customer_unit_price" in prediction_results:
        return float(prediction_results["customer_unit_price"])
    return float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyse cost structure and profitability at the forecast order volume.

    Required keys: ``predicted_daily_orders``, ``avg_item_price`` (customer unit
    price after subsidy), ``gross_profit_margin``, ``net_profit`` (monthly) and
    ``payback_period_months``. The payback value is ``math.inf`` when the store
    never pays back; it is never None.
    """
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    unit_price = _resolve_unit_price(project, prediction_results)

    econ = _compute_economics(project, daily_orders, unit_price)
    payback = _payback_months(float(project.initial_investment), econ["net_profit"])
    break_even = _break_even_daily_orders(econ["unit_contribution"], econ["monthly_fixed_costs"])

    payback_out = round(payback, 2) if math.isfinite(payback) else math.inf
    return {
        "predicted_daily_orders": round(daily_orders, 4),
        "avg_item_price": round(unit_price, 4),
        "gross_profit_margin": round(econ["gross_profit_margin"], 6),
        "net_profit": round(econ["net_profit"], 2),
        "payback_period_months": payback_out,
        "monthly_revenue": round(econ["monthly_revenue"], 2),
        "monthly_variable_costs": round(econ["monthly_variable_costs"], 2),
        "monthly_fixed_costs": round(econ["monthly_fixed_costs"], 2),
        "gross_profit": round(econ["gross_profit"], 2),
        "unit_contribution": round(econ["unit_contribution"], 4),
        "contribution_margin_rate": round(econ["contribution_margin_rate"], 6),
        "break_even_daily_orders": round(break_even, 4) if math.isfinite(break_even) else math.inf,
        "cost_items": econ["cost_items"],
        "applied_tiers": econ["applied_tiers"],
    }


def build_break_even_scenarios(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Build break-even scenarios across a range of daily order volumes.

    Returns ``break_even_daily_orders``, ``monthly_fixed_costs`` and a list
    ``scenarios`` of dicts with ``order_volume`` (daily orders), ``total_revenue``,
    ``total_cost`` and ``profit`` (monthly).
    """
    base_orders = float(analysis_results.get("predicted_daily_orders", 0.0))
    price = _resolve_unit_price(project, analysis_results)

    base_econ = _compute_economics(project, base_orders, price)
    fixed = base_econ["monthly_fixed_costs"]
    break_even = _break_even_daily_orders(base_econ["unit_contribution"], fixed)

    upper_candidates = [base_orders * 2.0, 10.0]
    if math.isfinite(break_even):
        upper_candidates.append(break_even * 1.5)
    upper = max(upper_candidates)

    scenarios = []
    for step in range(BREAK_EVEN_SCENARIO_STEPS + 1):
        orders = upper * step / BREAK_EVEN_SCENARIO_STEPS
        econ = _compute_economics(project, orders, price)
        revenue = econ["monthly_revenue"]
        cost = econ["monthly_variable_costs"] + fixed
        scenarios.append(
            {
                "order_volume": round(orders, 2),
                "total_revenue": round(revenue, 2),
                "total_cost": round(cost, 2),
                "profit": round(revenue - cost, 2),
            }
        )

    return {
        "break_even_daily_orders": break_even,
        "monthly_fixed_costs": fixed,
        "scenarios": scenarios,
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank input factors by their impact on monthly net profit.

    Each factor is raised and lowered by ``SENSITIVITY_STEP``; the impact score
    is half the absolute spread of resulting net profit. Returns
    ``sensitivity_analysis`` (sorted list of (factor, impact) tuples) and
    ``suggestions`` (list of strings).
    """
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVE_FACTORS:
        base_value = float(getattr(project, factor))
        up = _net_profit_for(project.copy_with(**{factor: base_value * (1.0 + SENSITIVITY_STEP)}))
        down = _net_profit_for(project.copy_with(**{factor: base_value * (1.0 - SENSITIVITY_STEP)}))
        impact = abs(up - down) / 2.0
        ranking.append((factor, round(impact, 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []

    gross_margin = float(results.get("gross_profit_margin", 1.0 - project.ingredient_cost_ratio - project.packaging_cost_ratio))
    net_profit = float(results.get("net_profit", 0.0))
    payback = results.get("payback_period_months", math.inf)
    orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = results.get("break_even_daily_orders", math.inf)

    if gross_margin < GROSS_MARGIN_BENCHMARK:
        suggestions.append(
            f"Gross profit margin {gross_margin:.1%} is below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark: "
            "negotiate bulk ingredient purchasing, control portions or revise menu pricing."
        )

    if net_profit <= 0:
        suggestions.append(
            "Monthly net profit is not positive at the forecast order volume: raise daily orders "
            "(traffic, conversion, category mix) or reduce fixed costs before opening."
        )

    if payback is None or not math.isfinite(payback) or payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark; "
            "consider lowering the initial investment or improving monthly profit."
        )
    elif payback > 0:
        suggestions.append(f"Payback period of {payback:.1f} months is within the {PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark.")

    if ranking:
        top = ranking[:3]
        names = ", ".join(name for name, _ in top)
        suggestions.append(
            f"Most sensitive factors (monthly net profit): {names}. Manage these closely and monitor them weekly."
        )

    if float(project.platform_subsidy_rate) > 0.10:
        suggestions.append(
            "Platform subsidy above 10% erodes the customer unit price; test a lower subsidy rate for margin protection."
        )

    if float(project.category_influence_factor) < 1.0:
        suggestions.append(
            "Category influence factor is below 1.0, which lowers forecast orders; review the category structure."
        )

    if break_even is not None and math.isfinite(break_even) and orders > 0 and orders < break_even * 1.2:
        suggestions.append(
            f"Forecast orders ({orders:.1f}/day) leave less than a 20% margin of safety over the "
            f"break-even volume ({break_even:.1f}/day)."
        )

    return suggestions
