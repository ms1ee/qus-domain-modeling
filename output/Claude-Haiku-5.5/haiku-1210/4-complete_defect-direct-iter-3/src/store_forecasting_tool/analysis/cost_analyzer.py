"""Cost structure analysis, contribution margin, break-even, KPIs and sensitivity."""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SENSITIVITY_CHANGE = 0.10

# Tiered cost structures: (minimum daily orders, value)
INGREDIENT_DISCOUNT_TIERS = ((500, 0.08), (300, 0.04), (0, 0.0))   # bulk purchase discount
DELIVERY_SUBSIDY_TIERS = ((400, 1.5), (250, 0.8), (0, 0.0))        # CNY per order subsidy

SENSITIVITY_FACTORS = (
    ("avg_item_price", ("price",)),
    ("daily_orders", ("orders",)),
    ("ingredient_cost_ratio", ("ingredient_ratio",)),
    ("packaging_cost_ratio", ("packaging_ratio",)),
    ("commission_rate", ("commission_rate",)),
    ("platform_fee_rate", ("platform_fee_rate",)),
    ("monthly_rent", ("rent",)),
    ("monthly_labor_cost", ("labor",)),
    ("monthly_marketing_cost", ("marketing",)),
    ("initial_investment", ("depreciation",)),
)


def _tier_value(volume: float, tiers) -> float:
    for threshold, value in tiers:
        if volume >= threshold:
            return value
    return 0.0


def _base_params(project: Project, orders: float, price: float) -> dict:
    return {
        "orders": float(orders),
        "price": float(price),
        "ingredient_ratio": project.ingredient_cost_ratio,
        "packaging_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
        "initial_investment": project.initial_investment,
    }


def _economics(p: dict) -> dict:
    """Core unit and monthly economics for a parameter set."""
    orders = p["orders"]
    price = p["price"]
    discount = _tier_value(orders, INGREDIENT_DISCOUNT_TIERS)

    ingredient_per_order = price * p["ingredient_ratio"] * (1.0 - discount)
    packaging_per_order = price * p["packaging_ratio"]
    commission_per_order = price * p["commission_rate"]
    platform_per_order = price * p["platform_fee_rate"]
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    subsidy_per_order = _tier_value(orders, DELIVERY_SUBSIDY_TIERS)
    contribution_per_order = price - variable_per_order + subsidy_per_order

    fixed_monthly = p["rent"] + p["labor"] + p["marketing"] + p["depreciation"]
    fixed_daily = fixed_monthly / DAYS_PER_MONTH
    daily_revenue = orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    monthly_profit = orders * contribution_per_order * DAYS_PER_MONTH - fixed_monthly

    if daily_revenue > 0:
        gross_margin = (daily_revenue - orders * (ingredient_per_order + packaging_per_order)) / daily_revenue * 100.0
    else:
        gross_margin = 0.0

    cash_monthly = monthly_profit + p["depreciation"]
    if cash_monthly > 0:
        payback = p["initial_investment"] / cash_monthly
    else:
        payback = math.inf

    if contribution_per_order > 0:
        break_even = fixed_daily / contribution_per_order
    else:
        break_even = math.inf

    variable_ratio = variable_per_order / price if price > 0 else 0.0

    return {
        "discount": discount,
        "ingredient_per_order": ingredient_per_order,
        "packaging_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_per_order": platform_per_order,
        "variable_per_order": variable_per_order,
        "variable_ratio": variable_ratio,
        "subsidy_per_order": subsidy_per_order,
        "contribution_per_order": contribution_per_order,
        "fixed_monthly": fixed_monthly,
        "fixed_daily": fixed_daily,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_profit": monthly_profit,
        "gross_margin": gross_margin,
        "payback": payback,
        "break_even": break_even,
    }


def _round_or_inf(value: float, digits: int = 2) -> float:
    return round(value, digits) if math.isfinite(value) else math.inf


def _category_contribution(project: Project, contribution_per_order: float) -> Dict[str, float]:
    """Mix-weighted unit contribution per category (CNY per order)."""
    total = sum(v for v in project.categories.values() if v > 0)
    if total <= 0:
        return {}
    return {
        name: round(contribution_per_order * ratio / total, 2)
        for name, ratio in project.categories.items()
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze cost structure and profitability.

    Keys: predicted_daily_orders, avg_item_price (subsidy-adjusted customer unit price),
    gross_profit_margin (percent), net_profit (monthly, CNY), payback_period_months.
    The payback is math.inf when the store never pays back.
    """
    orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(prediction_results.get("subsidy_adjusted_price", project.avg_item_price))
    econ = _economics(_base_params(project, orders, price))

    return {
        "predicted_daily_orders": round(orders, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(econ["gross_margin"], 2),
        "net_profit": round(econ["monthly_profit"], 2),
        "payback_period_months": _round_or_inf(econ["payback"], 2),
        "daily_revenue": round(econ["daily_revenue"], 2),
        "monthly_revenue": round(econ["monthly_revenue"], 2),
        "fixed_monthly_cost": round(econ["fixed_monthly"], 2),
        "fixed_daily_cost": round(econ["fixed_daily"], 2),
        "variable_cost_per_order": round(econ["variable_per_order"], 2),
        "variable_cost_ratio": round(econ["variable_ratio"], 4),
        "delivery_subsidy_per_order": econ["subsidy_per_order"],
        "contribution_per_order": round(econ["contribution_per_order"], 2),
        "ingredient_discount_rate": econ["discount"],
        "break_even_daily_orders": _round_or_inf(econ["break_even"], 2),
        "cost_structure": {
            "ingredient_per_order": round(econ["ingredient_per_order"], 2),
            "packaging_per_order": round(econ["packaging_per_order"], 2),
            "commission_per_order": round(econ["commission_per_order"], 2),
            "platform_fee_per_order": round(econ["platform_per_order"], 2),
            "rent_monthly": round(project.monthly_rent, 2),
            "labor_monthly": round(project.monthly_labor_cost, 2),
            "marketing_monthly": round(project.monthly_marketing_cost, 2),
            "depreciation_monthly": round(project.initial_investment / DEPRECIATION_MONTHS, 2),
        },
        "category_contribution": _category_contribution(project, econ["contribution_per_order"]),
    }


def _percent_change(base: float, new: float) -> float:
    if abs(base) < 1e-9:
        return new - base
    return (new - base) / abs(base) * 100.0


def _build_suggestions(project: Project, results: dict, ranking: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", math.inf))
    margin = float(results.get("gross_profit_margin", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", math.inf))

    if net < 0:
        suggestions.append(
            "Monthly net profit is negative; reduce fixed costs or raise daily order volume through conversion gains."
        )
    else:
        suggestions.append(
            f"Monthly net profit is positive ({net:,.0f} CNY); keep current operating efficiency."
        )
    if not math.isfinite(payback):
        suggestions.append(
            "The initial investment does not pay back under current assumptions; revisit rent, labor or pricing."
        )
    elif payback > 36:
        suggestions.append(f"Payback of {payback:.1f} months is long; consider a smaller investment scale.")
    elif payback > 24:
        suggestions.append(f"Payback of {payback:.1f} months is moderate; monitor cost control closely.")
    else:
        suggestions.append(f"Payback of {payback:.1f} months is attractive.")
    if math.isfinite(break_even) and orders < break_even:
        suggestions.append(
            f"Predicted orders ({orders:.1f}/day) are below break-even ({break_even:.1f}/day); "
            f"about {break_even - orders:.1f} more orders per day are needed."
        )
    if margin < 60:
        suggestions.append(
            f"Gross profit margin of {margin:.1f}% is low; negotiate ingredient costs or adjust menu pricing."
        )
    if project.ingredient_cost_ratio > 0.35:
        suggestions.append("Ingredient cost ratio is above 35%; expand bulk purchasing to unlock tiered discounts.")
    if project.platform_subsidy_rate > 0.10:
        suggestions.append("Platform subsidy rate is above 10%; limit subsidy depth to protect margins.")
    if ranking:
        top_name, top_value = ranking[0]
        suggestions.append(
            f"Most sensitive factor: {top_name} ({top_value:+.2f}% net profit change for a 10% change); "
            "prioritize managing it."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Sensitivity ranking (10% change per factor) and operational suggestions.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list[(factor name, percent change in monthly net profit)]}
        sorted by absolute impact, largest first.
    """
    orders = float(analysis_results.get("predicted_daily_orders", 0.0))
    price = float(analysis_results.get("avg_item_price", project.avg_item_price))
    base = _base_params(project, orders, price)
    base_profit = _economics(base)["monthly_profit"]

    ranking: List[Tuple[str, float]] = []
    for label, keys in SENSITIVITY_FACTORS:
        trial = dict(base)
        for key in keys:
            trial[key] = trial[key] * (1.0 + SENSITIVITY_CHANGE)
        new_profit = _economics(trial)["monthly_profit"]
        ranking.append((label, round(_percent_change(base_profit, new_profit), 2)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
