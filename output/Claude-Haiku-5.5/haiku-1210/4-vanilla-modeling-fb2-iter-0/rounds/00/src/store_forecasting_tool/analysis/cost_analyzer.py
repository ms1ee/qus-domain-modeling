"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""
from __future__ import annotations

import copy
import math
from dataclasses import asdict
from typing import Any, Dict, List, Mapping, Tuple

from ..core.cost_models import (
    DELIVERY_SUBSIDY_TIERS,
    INGREDIENT_COST_TIERS,
    CostItem,
    resolve_tier_discount,
)
from ..core.project_models import DEFAULT_PLATFORM_SUBSIDY_RATE
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30.0
ASSET_LIFE_MONTHS = 60.0
SENSITIVITY_SHOCK = 0.10
PAYBACK_BENCHMARK_MONTHS = 24.0
DELIVERY_VOLUME_TARGET = DELIVERY_SUBSIDY_TIERS[0].threshold

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "In-store conversion rate"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity_coefficient", "Price elasticity coefficient"),
    ("category_influence_factor", "Category influence factor"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform service fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)

GENERIC_SUGGESTIONS = (
    "Track order volumes by time slot and align staffing with the weekday, weekend and holiday curves.",
    "Review the category mix and promote the highest-contribution categories through set meals.",
    "Re-run this analysis monthly against actual orders to recalibrate exposure and conversion assumptions.",
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _extra(project: Any, attr: str, default: float) -> float:
    value = getattr(project, attr, default)
    return float(default if value is None else value)


def _compute_economics(project: Any, daily_orders: float) -> Dict[str, Any]:
    """Compute monthly economics for a given average daily order volume."""
    subsidy = _extra(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
    list_price = float(project.avg_item_price)
    customer_price = list_price * (1.0 - subsidy)
    monthly_orders = float(daily_orders) * DAYS_PER_MONTH

    ingredient_discount = resolve_tier_discount(INGREDIENT_COST_TIERS, monthly_orders)
    delivery_rebate = resolve_tier_discount(DELIVERY_SUBSIDY_TIERS, monthly_orders)

    ingredient_unit = list_price * float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_unit = list_price * float(project.packaging_cost_ratio)
    commission_unit = customer_price * float(project.commission_rate) * (1.0 - delivery_rebate)
    platform_unit = customer_price * float(project.platform_fee_rate)
    variable_unit = ingredient_unit + packaging_unit + commission_unit + platform_unit
    contribution_unit = customer_price - variable_unit

    monthly_revenue = customer_price * monthly_orders
    food_cost = (ingredient_unit + packaging_unit) * monthly_orders
    gross_profit = monthly_revenue - food_cost
    gross_margin = _safe_div(gross_profit, monthly_revenue)

    depreciation = float(project.initial_investment) / ASSET_LIFE_MONTHS
    fixed_items = [
        CostItem("Monthly rent", "fixed", float(project.monthly_rent)),
        CostItem("Core personnel salaries", "fixed", float(project.monthly_labor_cost)),
        CostItem("Promotional expenses", "fixed", float(project.monthly_marketing_cost)),
        CostItem("Equipment depreciation", "fixed", depreciation),
    ]
    variable_items = [
        CostItem("Ingredients", "variable", ingredient_unit * monthly_orders),
        CostItem("Packaging", "variable", packaging_unit * monthly_orders),
        CostItem("Platform commission", "variable", commission_unit * monthly_orders),
        CostItem("Platform service fee", "variable", platform_unit * monthly_orders),
    ]
    monthly_fixed = sum(item.amount for item in fixed_items)
    monthly_variable = variable_unit * monthly_orders
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    if contribution_unit > 0:
        break_even_monthly = monthly_fixed / contribution_unit
    else:
        break_even_monthly = math.inf
    break_even_daily = break_even_monthly / DAYS_PER_MONTH

    category_contributions = {
        name: float(ratio) * contribution_unit for name, ratio in project.categories.items()
    }

    return {
        "customer_unit_price": customer_price,
        "list_price": list_price,
        "monthly_orders": monthly_orders,
        "ingredient_discount": ingredient_discount,
        "delivery_rebate": delivery_rebate,
        "unit_variable_cost": variable_unit,
        "unit_contribution": contribution_unit,
        "contribution_margin_ratio": _safe_div(contribution_unit, customer_price),
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "net_profit": net_profit,
        "break_even_monthly_orders": break_even_monthly,
        "break_even_daily_orders": break_even_daily,
        "category_contributions": category_contributions,
        "cost_items": [asdict(item) for item in fixed_items + variable_items],
    }


def analyze_costs_and_profits(project: Any, prediction_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Analyse cost structure, unit contribution, break-even and payback for a project.

    Returns a dictionary; no value is None. ``payback_period_months`` is ``math.inf``
    when the store never pays back its initial investment.
    """
    daily_orders = float(prediction_results["average_daily_orders"])
    econ = _compute_economics(project, daily_orders)
    net_profit = econ["net_profit"]
    investment = float(project.initial_investment)

    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = math.inf

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": econ["customer_unit_price"],
        "list_price": econ["list_price"],
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": econ["monthly_orders"],
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_gross_profit": econ["monthly_gross_profit"],
        "monthly_variable_costs": econ["monthly_variable_costs"],
        "monthly_fixed_costs": econ["monthly_fixed_costs"],
        "unit_variable_cost": econ["unit_variable_cost"],
        "unit_contribution": econ["unit_contribution"],
        "contribution_margin_ratio": econ["contribution_margin_ratio"],
        "break_even_monthly_orders": econ["break_even_monthly_orders"],
        "break_even_daily_orders": econ["break_even_daily_orders"],
        "ingredient_discount": econ["ingredient_discount"],
        "delivery_rebate": econ["delivery_rebate"],
        "platform_subsidy_rate": float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)),
        "category_contributions": econ["category_contributions"],
        "cost_items": econ["cost_items"],
    }


def _with_value(project: Any, attr: str, value: float) -> Any:
    clone = copy.copy(project)
    setattr(clone, attr, value)
    return clone


def _evaluate_net_profit(project: Any) -> float:
    prediction = predict_daily_orders(project)
    econ = _compute_economics(project, prediction["average_daily_orders"])
    return econ["net_profit"]


def _describe_payback(months: float) -> str:
    return "never pays back" if math.isinf(months) else f"{months:.1f} months"


def _build_suggestions(project: Any, results: Mapping[str, Any],
                       impacts: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    rent_ratio = _safe_div(project.monthly_rent, revenue)
    labor_ratio = _safe_div(project.monthly_labor_cost, revenue)

    if float(results.get("net_profit", 0.0)) < 0:
        suggestions.append(
            "Net profit is negative: raise daily order volume through exposure and conversion "
            "improvements, or cut fixed costs (rent, labor, promotion) before opening."
        )
    payback = float(results.get("payback_period_months", math.inf))
    if math.isinf(payback) or payback > PAYBACK_BENCHMARK_MONTHS:
        suggestions.append(
            f"Payback period is {_describe_payback(payback)}, above the "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark: lower the initial investment "
            "or improve monthly net profit."
        )
    if rent_ratio > 0.12:
        suggestions.append(
            f"Rent takes {rent_ratio * 100:.1f}% of revenue (benchmark 12%): renegotiate the lease "
            "or relocate to a location with better traffic per rent dollar."
        )
    if labor_ratio > 0.25:
        suggestions.append(
            f"Labor costs are {labor_ratio * 100:.1f}% of revenue (benchmark 25%): optimise shift "
            "scheduling against the order curves and cross-train core staff."
        )
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"] * 1.1:
        suggestions.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio * 100:.1f}% (benchmark "
            f"{BENCHMARKS['ingredient_cost_ratio'] * 100:.0f}%): standardise portions and consolidate "
            "purchasing to reach the bulk-discount tiers."
        )
    if project.commission_rate > BENCHMARKS["commission_rate"]:
        suggestions.append(
            f"Platform commission of {project.commission_rate * 100:.1f}% is above the benchmark: "
            "grow member and direct-ordering channels to reduce platform dependence."
        )
    if project.conversion_rate < BENCHMARKS["conversion_rate"]:
        suggestions.append(
            f"In-store conversion of {project.conversion_rate * 100:.1f}% is below the benchmark: "
            "improve menu display and promote set meals in the leading category."
        )
    if float(results.get("delivery_rebate", 0.0)) == 0.0:
        suggestions.append(
            f"Grow monthly orders above {DELIVERY_VOLUME_TARGET:,.0f} to unlock delivery "
            "subsidy tiers on platform commissions."
        )
    if impacts:
        label, swing = impacts[0]
        suggestions.append(
            f"Most sensitive driver is '{label}': a ±{SENSITIVITY_SHOCK * 100:.0f}% change moves "
            f"monthly net profit by {swing:,.0f}; review it first in the monthly operating meeting."
        )

    for generic in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        suggestions.append(generic)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Any, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Rank factors by their impact on monthly net profit and suggest 3-5 improvement areas.

    Each factor is shocked by ±10%; the impact degree is the absolute swing in net profit.
    Returns {"suggestions": list[str], "sensitivity_analysis": list[(factor name, impact)]}
    sorted by impact in descending order.
    """
    impacts: List[Tuple[str, float]] = []
    for attr, label in SENSITIVITY_FACTORS:
        if not hasattr(project, attr):
            continue
        base_value = float(getattr(project, attr))
        low_profit = _evaluate_net_profit(
            _with_value(project, attr, base_value * (1.0 - SENSITIVITY_SHOCK))
        )
        high_profit = _evaluate_net_profit(
            _with_value(project, attr, base_value * (1.0 + SENSITIVITY_SHOCK))
        )
        impacts.append((label, float(abs(high_profit - low_profit))))
    impacts.sort(key=lambda pair: pair[1], reverse=True)

    suggestions = _build_suggestions(project, analysis_results, impacts)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}
