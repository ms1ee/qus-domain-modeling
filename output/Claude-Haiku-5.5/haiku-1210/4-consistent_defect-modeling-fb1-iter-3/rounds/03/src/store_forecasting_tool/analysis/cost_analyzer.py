"""Cost structure, contribution margin, break-even, sensitivity and improvement analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
SCENARIO_STEPS = 10
SENSITIVITY_SHOCK = 0.10
# Finite sentinel reported as the payback period when the store never pays back.
NEVER_PAYBACK_MONTHS = 999.0

# Tiered cost structure: discounts applied once the daily order threshold is reached.
TIERED_COST_RULES = (
    {
        "name": "bulk_ingredient_discount",
        "target": "ingredient",
        "threshold": 300.0,
        "discount_rate": 0.03,
        "description": "Ingredient bulk-purchase discount at 300+ daily orders",
    },
    {
        "name": "delivery_fee_subsidy",
        "target": "platform_fee",
        "threshold": 150.0,
        "discount_rate": 0.20,
        "description": "Delivery platform fee subsidy at 150+ daily orders",
    },
)

# Relative price index per category, used to derive category unit prices.
CATEGORY_PRICE_INDEX: Dict[str, float] = {
    "main meal": 1.0,
    "set meal": 1.3,
    "drink": 0.4,
    "dessert": 0.6,
    "snack": 0.5,
    "breakfast": 0.7,
}

# (Project attribute, display label) in the fixed order parameters are entered.
SENSITIVITY_PARAMETERS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "In-store conversion rate"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly core labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("commission_rate", "Platform commission rate"),
    ("platform_fee_rate", "Platform delivery fee rate"),
    ("initial_investment", "Initial investment"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("price_elasticity", "Price elasticity coefficient"),
    ("category_influence_factor", "Category influence factor"),
)

GENERIC_SUGGESTIONS = (
    "Shift promotions toward weekdays with lower order volume to flatten the weekly demand curve.",
    "Review the platform subsidy rate against the price elasticity; a smaller subsidy protects unit price.",
    "Track actual daily orders against the forecast and re-run the analysis every month.",
    "Use the tiered volume thresholds (150 and 300 daily orders) as concrete operating targets.",
)


def _finite(value: float) -> bool:
    return math.isfinite(value)


def effective_cost_ratios(project: Project, daily_orders: float) -> Tuple[Dict[str, float], List[Dict[str, Any]]]:
    """Apply tiered cost rules to the variable cost ratios."""
    ratios = {
        "ingredient": float(project.ingredient_cost_ratio),
        "packaging": float(project.packaging_cost_ratio),
        "commission": float(project.commission_rate),
        "platform_fee": float(project.platform_fee_rate),
    }
    applied: List[Dict[str, Any]] = []
    for rule in TIERED_COST_RULES:
        if daily_orders >= rule["threshold"]:
            ratios[rule["target"]] *= (1.0 - rule["discount_rate"])
            applied.append({
                "name": rule["name"],
                "threshold": rule["threshold"],
                "discount_rate": rule["discount_rate"],
                "description": rule["description"],
            })
    return ratios, applied


def _category_contributions(project: Project, unit_price: float,
                            contribution_rate: float) -> Dict[str, Dict[str, float]]:
    weights = {name: ratio for name, ratio in project.categories.items() if ratio > 0}
    total = sum(weights.values())
    if total <= 0:
        return {}
    weighted_index = sum(
        ratio * CATEGORY_PRICE_INDEX.get(name.strip().lower(), 1.0)
        for name, ratio in weights.items()
    ) / total
    result: Dict[str, Dict[str, float]] = {}
    for name, ratio in weights.items():
        index = CATEGORY_PRICE_INDEX.get(name.strip().lower(), 1.0)
        category_price = unit_price * index / weighted_index if weighted_index > 0 else unit_price
        result[name] = {
            "proportion": ratio / total,
            "unit_price": category_price,
            "unit_contribution": category_price * contribution_rate,
            "contribution_rate": contribution_rate,
        }
    return result


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze cost structure, profitability, break-even and payback."""
    daily_orders = float(prediction_results.get(
        "average_daily_orders", prediction_results.get("predicted_daily_orders", 0.0)))
    daily_orders = max(0.0, daily_orders)
    unit_price = float(prediction_results.get(
        "customer_unit_price", prediction_results.get("avg_item_price", project.avg_item_price)))
    base_price = float(prediction_results.get("base_item_price", project.avg_item_price))

    ratios, applied_tiers = effective_cost_ratios(project, daily_orders)
    variable_ratio = sum(ratios.values())
    contribution_rate = 1.0 - variable_ratio
    unit_contribution = unit_price * contribution_rate

    monthly_revenue = daily_orders * unit_price * DAYS_PER_MONTH
    variable_breakdown = {key: monthly_revenue * value for key, value in ratios.items()}
    monthly_variable = sum(variable_breakdown.values())

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "equipment_depreciation": depreciation,
        "core_labor": float(project.monthly_labor_cost),
        "promotion": float(project.monthly_marketing_cost),
    }
    monthly_fixed = sum(fixed_breakdown.values())

    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    cash_flow = net_profit + depreciation

    gross_profit = monthly_revenue - variable_breakdown["ingredient"] - variable_breakdown["packaging"]
    gross_profit_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit_margin = net_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    investment = float(project.initial_investment)
    if investment <= 0:
        payback_months = 0.0
    elif cash_flow > 0:
        payback_months = investment / cash_flow
    else:
        # The store never pays back under the current parameters.
        payback_months = NEVER_PAYBACK_MONTHS

    if contribution_rate > 0 and unit_price > 0:
        break_even_orders = monthly_fixed / (contribution_rate * unit_price * DAYS_PER_MONTH)
    else:
        break_even_orders = float("inf")

    finite_break_even = break_even_orders if _finite(break_even_orders) else 0.0
    max_orders = max(daily_orders * 2.0, finite_break_even * 1.5, 50.0)
    scenarios: List[Dict[str, float]] = []
    for step in range(SCENARIO_STEPS + 1):
        volume = max_orders * step / SCENARIO_STEPS
        revenue = volume * unit_price * DAYS_PER_MONTH
        cost = monthly_fixed + revenue * variable_ratio
        scenarios.append({"order_volume": volume, "total_revenue": revenue, "total_cost": cost})

    rent_to_revenue = project.monthly_rent / monthly_revenue if monthly_revenue > 0 else 0.0
    labor_to_revenue = project.monthly_labor_cost / monthly_revenue if monthly_revenue > 0 else 0.0

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": base_price,
        "customer_unit_price": unit_price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "net_profit_margin": net_profit_margin,
        "monthly_revenue": monthly_revenue,
        "monthly_cash_flow": cash_flow,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_variable_costs": monthly_variable,
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
        "unit_contribution": unit_contribution,
        "contribution_rate": contribution_rate,
        "category_contributions": _category_contributions(project, unit_price, contribution_rate),
        "break_even_daily_orders": break_even_orders,
        "rent_to_revenue": rent_to_revenue,
        "labor_to_revenue": labor_to_revenue,
        "applied_tiers": applied_tiers,
        "scenarios": scenarios,
    }


def _build_suggestions(project: Project, analysis: Dict[str, Any],
                       ranking: List[Tuple[str, float]]) -> List[str]:
    revenue = float(analysis["monthly_revenue"])
    variable = analysis["variable_cost_breakdown"]

    def share(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    candidates: List[str] = []
    ingredient_share = share(variable["ingredient"])
    if ingredient_share > 0.35:
        candidates.append(
            f"Ingredient cost is {ingredient_share:.1%} of revenue (benchmark 35%): standardize "
            "portions, consolidate suppliers and use bulk-purchase tiers."
        )
    labor_share = float(analysis["labor_to_revenue"])
    if labor_share > 0.25:
        candidates.append(
            f"Core labor is {labor_share:.1%} of revenue (benchmark 25%): optimize shift scheduling "
            "and cross-train staff for off-peak hours."
        )
    rent_share = float(analysis["rent_to_revenue"])
    if rent_share > 0.10:
        candidates.append(
            f"Rent is {rent_share:.1%} of revenue (benchmark 10%): renegotiate lease terms or "
            "consider a smaller footprint."
        )
    channel_share = share(variable["commission"] + variable["platform_fee"])
    if channel_share > 0.20:
        candidates.append(
            f"Platform commissions and fees take {channel_share:.1%} of revenue: grow private-domain "
            "ordering and membership to shift orders off-platform."
        )
    if project.conversion_rate < 0.25:
        candidates.append(
            f"In-store conversion of {project.conversion_rate:.1%} trails the 25% benchmark: refresh "
            "menu merchandising and the category mix."
        )
    payback = float(analysis["payback_period_months"])
    if not _finite(payback) or payback > 24:
        candidates.append(
            "Payback period exceeds the 24-month target: reduce the initial investment or raise "
            "order volume."
        )
    if float(analysis["net_profit"]) < 0:
        break_even = float(analysis["break_even_daily_orders"])
        target = f"{break_even:.0f} orders per day" if _finite(break_even) else "a reachable volume"
        candidates.append(f"The store is loss-making at the forecast volume; target {target} to break even.")
    if ranking:
        candidates.append(
            f"The most sensitive driver is '{ranking[0][0]}': monitor it weekly and set alert thresholds."
        )
    categories = analysis.get("category_contributions", {})
    if categories:
        best = max(categories.items(), key=lambda item: item[1]["unit_contribution"])
        candidates.append(
            f"Feature the highest-contribution category '{best[0]}' in promotions and menu placement."
        )

    suggestions = candidates[:5]
    for generic in GENERIC_SUGGESTIONS:
        if len(suggestions) >= 3:
            break
        if generic not in suggestions:
            suggestions.append(generic)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by their impact on monthly net profit and generate suggestions.

    Each parameter is raised by 10% (or set to 0.1 when zero) and the absolute change in
    net profit is recorded. ``sensitivity_analysis`` is sorted by impact (descending).
    """
    base_net_profit = float(analysis_results["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for attribute, label in SENSITIVITY_PARAMETERS:
        trial = copy.deepcopy(project)
        current = float(getattr(trial, attribute))
        shocked = current * (1.0 + SENSITIVITY_SHOCK) if current != 0 else SENSITIVITY_SHOCK
        setattr(trial, attribute, shocked)
        prediction = predict_daily_orders(trial)
        trial_result = analyze_costs_and_profits(trial, prediction)
        impact = abs(float(trial_result["net_profit"]) - base_net_profit)
        impacts.append((label, float(impact)))

    ranking = sorted(impacts, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
