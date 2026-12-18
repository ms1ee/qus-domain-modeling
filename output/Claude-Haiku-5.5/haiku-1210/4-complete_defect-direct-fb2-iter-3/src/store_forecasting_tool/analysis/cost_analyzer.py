"""Fixed/variable cost analysis, contribution margin, break-even, payback and sensitivity."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
SENSITIVITY_STEP = 0.10

# Tiered cost structures: (minimum daily orders, value), checked from highest threshold down.
INGREDIENT_DISCOUNT_TIERS: List[Tuple[float, float]] = [(600.0, 0.05), (300.0, 0.03)]
PLATFORM_SUBSIDY_TIERS: List[Tuple[float, float]] = [(400.0, 0.01)]

# Relative unit price multipliers per category (normalized to a weighted mean of 1.0).
CATEGORY_PRICE_MULTIPLIER: Dict[str, float] = {
    "drink": 0.4,
    "beverage": 0.4,
    "dessert": 0.6,
    "snack": 0.7,
    "side": 0.8,
    "main": 1.2,
    "meal": 1.2,
}

SENSITIVITY_FACTORS = [
    ("daily_orders", "orders"),
    ("avg_item_price", "price"),
    ("ingredient_cost_ratio", "ingredient"),
    ("packaging_cost_ratio", "packaging"),
    ("commission_rate", "commission"),
    ("platform_fee_rate", "platform"),
    ("monthly_rent", "rent"),
    ("monthly_labor_cost", "labor"),
    ("monthly_marketing_cost", "marketing"),
]


def _tier_value(orders: float, tiers: List[Tuple[float, float]]) -> float:
    for threshold, value in tiers:
        if orders >= threshold:
            return value
    return 0.0


def _build_params(project: Project, orders: float, price: float) -> Dict[str, float]:
    return {
        "orders": orders,
        "price": price,
        "ingredient": project.ingredient_cost_ratio,
        "packaging": project.packaging_cost_ratio,
        "commission": project.commission_rate,
        "platform": project.platform_fee_rate,
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }


def _economics(params: Dict[str, float]) -> Dict[str, Any]:
    """Core monthly economics for a given parameter set."""
    orders = max(params["orders"], 0.0)
    price = max(params["price"], 0.0)

    discount = _tier_value(orders, INGREDIENT_DISCOUNT_TIERS)
    platform_subsidy = _tier_value(orders, PLATFORM_SUBSIDY_TIERS)

    ingredient_ratio = params["ingredient"] * (1.0 - discount)
    packaging_ratio = params["packaging"]
    commission_ratio = params["commission"]
    platform_ratio = max(params["platform"] - platform_subsidy, 0.0)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    monthly_revenue = orders * price * DAYS_PER_MONTH
    variable_breakdown = {
        "ingredient": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
    }
    fixed_breakdown = {
        "rent": params["rent"],
        "labor": params["labor"],
        "marketing": params["marketing"],
        "depreciation": params["depreciation"],
    }
    variable_total = sum(variable_breakdown.values())
    fixed_total = sum(fixed_breakdown.values())
    net_profit = monthly_revenue - variable_total - fixed_total

    if monthly_revenue > 0:
        gross_margin = (
            monthly_revenue - variable_breakdown["ingredient"] - variable_breakdown["packaging"]
        ) / monthly_revenue
    else:
        gross_margin = 0.0

    contribution_per_order = price * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        break_even_orders = fixed_total / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_orders = float("inf")

    return {
        "monthly_revenue": monthly_revenue,
        "variable_total": variable_total,
        "variable_breakdown": variable_breakdown,
        "fixed_total": fixed_total,
        "fixed_breakdown": fixed_breakdown,
        "net_profit": net_profit,
        "gross_profit_margin": gross_margin,
        "variable_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "break_even_daily_orders": break_even_orders,
        "ingredient_discount": discount,
        "platform_fee_subsidy": platform_subsidy,
    }


def _payback(investment: float, monthly_cash_flow: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_cash_flow <= 0:
        return NEVER_PAYBACK_MONTHS
    return min(investment / monthly_cash_flow, NEVER_PAYBACK_MONTHS)


def _category_contributions(project: Project, price: float, variable_ratio: float) -> Dict[str, Dict[str, float]]:
    total_share = sum(max(v, 0.0) for v in project.categories.values())
    if total_share <= 0:
        return {}
    raw = {
        name: CATEGORY_PRICE_MULTIPLIER.get(name.strip().lower(), 1.0)
        for name in project.categories
    }
    weighted = sum((max(share, 0.0) / total_share) * raw[name] for name, share in project.categories.items())
    result: Dict[str, Dict[str, float]] = {}
    for name, share in project.categories.items():
        multiplier = raw[name] / weighted if weighted > 0 else 1.0
        unit_price = price * multiplier
        unit_contribution = unit_price * (1.0 - variable_ratio)
        result[name] = {
            "share": max(share, 0.0) / total_share,
            "unit_price": unit_price,
            "unit_contribution": unit_contribution,
            "contribution_margin": (1.0 - variable_ratio),
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute KPIs, cost structure, contribution margins, break-even and payback.

    No returned value is None. An unreachable break-even is float('inf');
    a store that never pays back reports NEVER_PAYBACK_MONTHS.
    """
    orders = float(prediction_results.get("daily_orders", 0.0))
    default_price = project.avg_item_price * (1.0 - project.subsidy_rate)
    price = float(prediction_results.get("effective_price", default_price))

    params = _build_params(project, orders, price)
    econ = _economics(params)
    cash_flow = econ["net_profit"] + params["depreciation"]
    payback = _payback(project.initial_investment, cash_flow)

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": econ["gross_profit_margin"],
        "net_profit": econ["net_profit"],
        "payback_period_months": payback,
        "monthly_revenue": econ["monthly_revenue"],
        "monthly_fixed_costs": econ["fixed_total"],
        "monthly_variable_costs": econ["variable_total"],
        "variable_cost_ratio": econ["variable_ratio"],
        "contribution_per_order": econ["contribution_per_order"],
        "break_even_daily_orders": econ["break_even_daily_orders"],
        "ingredient_discount": econ["ingredient_discount"],
        "platform_fee_subsidy": econ["platform_fee_subsidy"],
        "monthly_cash_flow": cash_flow,
        "cost_structure": {
            "fixed": econ["fixed_breakdown"],
            "variable": econ["variable_breakdown"],
        },
        "category_contributions": _category_contributions(project, price, econ["variable_ratio"]),
    }


def _params_from_results(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, float]:
    orders = float(analysis_results.get("predicted_daily_orders", 0.0))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price * (1.0 - project.subsidy_rate)))
    return _build_params(project, orders, price)


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by impact on net profit of a +10% change; generate suggestions.

    ``sensitivity_analysis`` holds (factor name, relative net profit change)
    pairs sorted by absolute impact, largest first. If base net profit is zero,
    the absolute change is reported instead.
    """
    base_params = _params_from_results(project, analysis_results)
    base = _economics(base_params)
    base_net = base["net_profit"]

    impacts: List[Tuple[str, float]] = []
    for factor_name, key in SENSITIVITY_FACTORS:
        perturbed = dict(base_params)
        perturbed[key] = perturbed[key] * (1.0 + SENSITIVITY_STEP)
        new_net = _economics(perturbed)["net_profit"]
        delta = new_net - base_net
        value = delta / abs(base_net) if abs(base_net) > 1e-9 else delta
        impacts.append((factor_name, round(float(value), 4)))
    impacts.sort(key=lambda pair: abs(pair[1]), reverse=True)

    partial_results = dict(analysis_results)
    partial_results.setdefault("net_profit", base_net)
    suggestions = _build_suggestions(project, partial_results, impacts, base)
    return {"suggestions": suggestions, "sensitivity_analysis": impacts}


def _build_suggestions(
    project: Project,
    results: Dict[str, Any],
    impacts: List[Tuple[str, float]],
    base: Dict[str, Any],
) -> List[str]:
    suggestions: List[str] = []
    payback = float(results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    net_profit = float(results.get("net_profit", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", base["break_even_daily_orders"]))
    revenue = float(base["monthly_revenue"])

    if payback >= NEVER_PAYBACK_MONTHS:
        suggestions.append(
            "The store does not pay back under current assumptions; reduce fixed costs "
            "(rent, labor, marketing) or increase daily order volume."
        )
    elif payback > 24:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds 24 months; review the initial investment."
        )
    if net_profit < 0:
        suggestions.append("Monthly net profit is negative at the predicted order volume.")

    if math.isfinite(break_even) and orders > 0:
        if break_even > orders:
            gap = (break_even / orders - 1.0) * 100
            suggestions.append(
                f"Break-even requires {break_even:.0f} orders/day, {gap:.0f}% above the forecast."
            )
        else:
            margin = (1.0 - break_even / orders) * 100
            suggestions.append(
                f"Forecast volume is {margin:.0f}% above break-even ({break_even:.0f} orders/day)."
            )
    elif not math.isfinite(break_even):
        suggestions.append("Contribution per order is non-positive; break-even is not reachable.")

    gross_margin = float(results.get("gross_profit_margin", base.get("gross_profit_margin", 0.0)))
    if gross_margin < 0.5:
        suggestions.append(
            f"Gross profit margin is {gross_margin:.1%}; negotiate ingredient costs or adjust pricing."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.15:
            suggestions.append(f"Rent takes {rent_ratio:.1%} of revenue (benchmark <= 15%).")
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.25:
            suggestions.append(f"Labor takes {labor_ratio:.1%} of revenue (benchmark <= 25%).")
    if project.ingredient_cost_ratio > 0.35:
        suggestions.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the 35% benchmark."
        )

    if impacts:
        top_name, top_value = impacts[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} ({top_value:+.1%} net profit change per +10%); "
            "prioritize managing it."
        )

    if not suggestions:
        suggestions.append("Store economics look healthy under current assumptions.")
    return suggestions
