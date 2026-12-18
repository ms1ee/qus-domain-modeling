"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import dataclasses
from typing import Dict, List, Tuple

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
NO_PAYBACK_SENTINEL = 999.0
NO_BREAK_EVEN_SENTINEL = 99999.0
INGREDIENT_TIERS = ((300000.0, 0.92), (150000.0, 0.96))
DELIVERY_SUBSIDY_TIERS = ((250000.0, 0.85), (120000.0, 0.95))
SCENARIO_MULTIPLIERS = (0.5, 0.75, 1.0, 1.25, 1.5)
SENSITIVITY_STEP = 0.10

_SENSITIVITY_FACTORS: List[Tuple[str, str]] = [
    ("Daily order volume", "__orders__"),
    ("Customer unit price", "__price__"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Initial investment", "initial_investment"),
]


def _tier_multiplier(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, multiplier in tiers:
        if value >= threshold:
            return multiplier
    return 1.0


def compute_monthly_economics(project: Project, daily_orders: float, unit_price: float) -> dict:
    """Compute monthly economics for a given daily order volume and unit price."""
    revenue = max(daily_orders, 0.0) * max(unit_price, 0.0) * DAYS_PER_MONTH
    ingredient_mult = _tier_multiplier(revenue, INGREDIENT_TIERS)
    delivery_mult = _tier_multiplier(revenue, DELIVERY_SUBSIDY_TIERS)

    ingredient = revenue * project.ingredient_cost_ratio * ingredient_mult
    packaging = revenue * project.packaging_cost_ratio
    commission = revenue * project.commission_rate
    platform = revenue * project.platform_fee_rate * delivery_mult
    variable = ingredient + packaging + commission + platform

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    fixed = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient - packaging
    contribution = revenue - variable
    net = contribution - fixed
    return {
        "revenue": revenue,
        "variable_costs": variable,
        "fixed_costs": fixed,
        "gross_profit": gross_profit,
        "contribution_margin": contribution,
        "net_profit": net,
        "cost_breakdown": {
            "ingredient": ingredient,
            "packaging": packaging,
            "commission": commission,
            "platform_fee": platform,
            "depreciation": depreciation,
            "rent": rent,
            "labor": labor,
            "marketing": marketing,
        },
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze costs, margins, payback and break-even from prediction results.

    ``net_profit`` is the monthly net profit. No returned value is None.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("effective_item_price", project.avg_item_price))

    econ = compute_monthly_economics(project, orders, price)
    revenue = econ["revenue"]
    variable_ratio = econ["variable_costs"] / revenue if revenue > 0 else 0.0
    contribution_per_order = price * (1.0 - variable_ratio)
    contribution_margin_ratio = econ["contribution_margin"] / revenue if revenue > 0 else 0.0
    gross_margin = econ["gross_profit"] / revenue if revenue > 0 else 0.0
    net = econ["net_profit"]

    investment = project.initial_investment
    if investment <= 0:
        payback = 0.0
    elif net > 0:
        payback = min(investment / net, NO_PAYBACK_SENTINEL)
    else:
        payback = NO_PAYBACK_SENTINEL

    if contribution_per_order > 0 and price > 0:
        break_even = econ["fixed_costs"] / (contribution_per_order * DAYS_PER_MONTH)
        break_even = min(break_even, NO_BREAK_EVEN_SENTINEL)
    else:
        break_even = NO_BREAK_EVEN_SENTINEL

    scenarios = []
    for mult in SCENARIO_MULTIPLIERS:
        scen_orders = orders * mult
        scen = compute_monthly_economics(project, scen_orders, price)
        scenarios.append({
            "daily_orders": scen_orders,
            "revenue": scen["revenue"],
            "total_cost": scen["variable_costs"] + scen["fixed_costs"],
            "net_profit": scen["net_profit"],
        })

    result = {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "monthly_revenue": revenue,
        "monthly_variable_costs": econ["variable_costs"],
        "monthly_fixed_costs": econ["fixed_costs"],
        "variable_cost_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "gross_profit_margin": gross_margin,
        "net_profit": net,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
        "cost_breakdown": econ["cost_breakdown"],
        "break_even_scenarios": scenarios,
    }
    for key in ("weekday_orders", "weekend_orders", "holiday_orders", "fluctuation_curve"):
        if prediction_results.get(key) is not None:
            result[key] = prediction_results[key]
    return result


def _net_profit(project: Project, orders: float, price: float) -> float:
    return compute_monthly_economics(project, orders, price)["net_profit"]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit and suggest improvement areas.

    ``sensitivity_analysis`` holds (factor name, relative net-profit change for a
    +10% change in the factor), sorted by absolute impact.
    ``suggestions`` lists the data-driven key areas, the number of which depends
    on how many benchmark or sensitivity thresholds are breached.
    """
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = _net_profit(project, orders, price)
    denom = max(abs(base), 1.0)

    rows: List[Tuple[str, float]] = []
    for label, key in _SENSITIVITY_FACTORS:
        if key == "__orders__":
            new_net = _net_profit(project, orders * (1 + SENSITIVITY_STEP), price)
        elif key == "__price__":
            new_net = _net_profit(project, orders, price * (1 + SENSITIVITY_STEP))
        else:
            value = float(getattr(project, key))
            changed = dataclasses.replace(project, **{key: value * (1 + SENSITIVITY_STEP)})
            new_net = _net_profit(changed, orders, price)
        rows.append((label, round((new_net - base) / denom, 4)))
    rows.sort(key=lambda r: abs(r[1]), reverse=True)

    econ = compute_monthly_economics(project, orders, price)
    revenue = econ["revenue"]
    issues: List[Tuple[float, str]] = []

    if revenue > 0:
        shares = {k: v / revenue for k, v in econ["cost_breakdown"].items()}
        ingredient_share = shares["ingredient"]
        if ingredient_share > 0.38:
            issues.append((ingredient_share / 0.38 - 1.0,
                           f"Ingredient cost is {ingredient_share:.1%} of revenue (benchmark 28%-38%): "
                           "negotiate bulk purchasing and tighten portion control."))
        rent_share = shares["rent"]
        if rent_share > 0.12:
            issues.append((rent_share / 0.12 - 1.0,
                           f"Rent is {rent_share:.1%} of revenue (benchmark 6%-12%): "
                           "review lease terms or relocate to a lower-cost area."))
        labor_share = shares["labor"]
        if labor_share > 0.30:
            issues.append((labor_share / 0.30 - 1.0,
                           f"Labor cost is {labor_share:.1%} of revenue (benchmark 20%-30%): "
                           "optimize shift scheduling and core staffing levels."))
        marketing_share = shares["marketing"]
        if marketing_share > 0.05:
            issues.append((marketing_share / 0.05 - 1.0,
                           f"Marketing spend is {marketing_share:.1%} of revenue (benchmark 2%-5%): "
                           "shift to higher-return local promotions."))
        channel_share = shares["commission"] + shares["platform_fee"]
        if channel_share > 0.15:
            issues.append((channel_share / 0.15 - 1.0,
                           f"Platform commissions and fees take {channel_share:.1%} of revenue: "
                           "grow direct in-store and private-domain orders."))

    if econ["net_profit"] < 0:
        issues.append((1.0, "The store is loss-making at the forecast volume: raise order volume "
                            "or reduce fixed costs before opening."))
    else:
        payback = analysis_results.get("payback_period_months", 0.0)
        if payback > 24:
            issues.append((payback / 24.0 - 1.0,
                           f"Payback period is {payback:.1f} months (target 24 or fewer): "
                           "reduce initial investment or improve margins."))

    break_even = float(analysis_results.get("break_even_daily_orders", 0.0))
    if orders > 0 and break_even < NO_BREAK_EVEN_SENTINEL:
        safety = (orders - break_even) / orders
        if safety < 0.20:
            issues.append((0.20 - safety + 0.01,
                           f"Margin of safety is only {safety:.1%} above break-even: "
                           "build demand through category expansion and conversion improvements."))

    if rows and abs(rows[0][1]) > 0.05:
        issues.append((abs(rows[0][1]),
                       f"Net profit is most sensitive to '{rows[0][0]}' "
                       f"({rows[0][1]:+.1%} per 10% change): monitor and manage it closely."))

    issues.sort(key=lambda t: t[0], reverse=True)
    flagged = [i for i in issues if i[0] > 0]
    n_areas = min(5, max(1, len(flagged)))
    if flagged:
        suggestions = [text for _, text in flagged[:n_areas]]
    else:
        suggestions = ["Operating metrics are within benchmark ranges; maintain current cost "
                       "discipline and monitor the key sensitivity drivers."]

    return {"suggestions": suggestions, "sensitivity_analysis": rows}
