"""Cost structure, profit, break-even, contribution and sensitivity analysis."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project, SENSITIVITY_PARAMETERS
from .prediction_engine import CATEGORY_INFLUENCE_FACTORS, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36


@dataclass(frozen=True)
class TieredCostRule:
    threshold: float
    discountRate: float
    tierLevel: int


# Ingredient bulk-purchasing discount, keyed by monthly revenue (CNY).
INGREDIENT_TIER_RULES = (
    TieredCostRule(0.0, 0.00, 0),
    TieredCostRule(100000.0, 0.03, 1),
    TieredCostRule(200000.0, 0.06, 2),
)

# Delivery platform fee subsidy, keyed by monthly order count.
DELIVERY_SUBSIDY_TIER_RULES = (
    TieredCostRule(0.0, 0.00, 0),
    TieredCostRule(6000.0, 0.05, 1),
    TieredCostRule(12000.0, 0.10, 2),
)


def tier_discount(value: float, rules: Tuple[TieredCostRule, ...]) -> float:
    """Return the discount rate of the highest tier whose threshold is reached."""
    rate = 0.0
    for rule in sorted(rules, key=lambda r: r.threshold):
        if value >= rule.threshold:
            rate = rule.discountRate
    return rate


def build_economics(project: Project, daily_orders: float, avg_item_price: float) -> Dict[str, Any]:
    """Build the full monthly economics of the store for a given volume and price."""
    daily = max(float(daily_orders), 0.0)
    price = max(float(avg_item_price), 0.0)

    monthly_orders = daily * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_discount = tier_discount(monthly_revenue, INGREDIENT_TIER_RULES)
    delivery_discount = tier_discount(monthly_orders, DELIVERY_SUBSIDY_TIER_RULES)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    platform_ratio = project.platform_fee_rate * (1.0 - delivery_discount)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "Rent": float(project.monthly_rent),
        "Core personnel labor": float(project.monthly_labor_cost),
        "Promotion expense": float(project.monthly_marketing_cost),
        "Equipment depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_breakdown.values())

    variable_breakdown = {
        "Ingredients": monthly_revenue * ingredient_ratio,
        "Packaging": monthly_revenue * packaging_ratio,
        "Sales commission": monthly_revenue * commission_ratio,
        "Platform commission": monthly_revenue * platform_ratio,
    }
    monthly_variable = sum(variable_breakdown.values())

    cost_breakdown: List[Dict[str, Any]] = []
    for name, amount in variable_breakdown.items():
        cost_breakdown.append({"item": name, "cost_type": "variable", "amount": amount})
    for name, amount in fixed_breakdown.items():
        cost_breakdown.append({"item": name, "cost_type": "fixed", "amount": amount})

    contribution_per_order = price * (1.0 - variable_ratio)
    monthly_net = monthly_revenue - monthly_variable - monthly_fixed
    gross_margin = (1.0 - ingredient_ratio - packaging_ratio) * 100.0

    return {
        "daily_orders": daily,
        "avg_item_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_depreciation": depreciation,
        "monthly_net_profit": monthly_net,
        "variable_cost_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": 1.0 - variable_ratio,
        "gross_profit_margin": gross_margin,
        "ingredient_discount": ingredient_discount,
        "delivery_discount": delivery_discount,
        "ingredient_cost_ratio_effective": ingredient_ratio,
        "packaging_cost_ratio": packaging_ratio,
        "commission_ratio": commission_ratio,
        "platform_fee_ratio_effective": platform_ratio,
        "cost_breakdown": cost_breakdown,
    }


def calculate_payback_months(initial_investment: float, monthly_net_profit: float) -> float:
    """Payback period in months; -1.0 means the store never pays back."""
    if initial_investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return -1.0
    return float(initial_investment) / monthly_net_profit


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute KPIs: daily orders, unit price, gross margin, net profit and payback."""
    daily = float(prediction_results.get("predicted_daily_orders", 0.0))
    price = float(prediction_results.get("avg_item_price", project.avg_item_price))
    eco = build_economics(project, daily, price)
    payback = calculate_payback_months(project.initial_investment, eco["monthly_net_profit"])
    return {
        "predicted_daily_orders": round(daily, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(eco["gross_profit_margin"], 2),
        "net_profit": round(eco["monthly_net_profit"], 2),
        "payback_period_months": round(payback, 2),
    }


def compute_break_even(project: Project, daily_orders: float, avg_item_price: float) -> Dict[str, Any]:
    """Break-even analysis with scenarios and volume curves for charting."""
    eco = build_economics(project, daily_orders, avg_item_price)
    price = eco["avg_item_price"]
    fixed = eco["monthly_fixed_costs"]
    cpo = eco["contribution_per_order"]
    daily = eco["daily_orders"]

    reachable = cpo > 0
    if reachable:
        be_monthly_orders = fixed / cpo
        be_daily_orders = be_monthly_orders / DAYS_PER_MONTH
        be_monthly_revenue = be_monthly_orders * price
        be_daily_revenue = be_daily_orders * price
    else:
        be_monthly_orders = -1.0
        be_daily_orders = -1.0
        be_monthly_revenue = -1.0
        be_daily_revenue = -1.0

    margin_of_safety = ((daily - be_daily_orders) / daily * 100.0
                        if reachable and daily > 0 else 0.0)

    scenarios = []
    for label, factor in (("Pessimistic (-20%)", 0.8), ("Base", 1.0), ("Optimistic (+20%)", 1.2)):
        s_eco = build_economics(project, daily * factor, price)
        scenarios.append({
            "scenario": label,
            "daily_orders": round(daily * factor, 2),
            "monthly_revenue": round(s_eco["monthly_revenue"], 2),
            "monthly_total_cost": round(s_eco["monthly_variable_cost"] + s_eco["monthly_fixed_costs"], 2),
            "monthly_net_profit": round(s_eco["monthly_net_profit"], 2),
        })

    max_volume = 1.5 * max(daily, be_daily_orders if reachable else 0.0, 1.0)
    volume_grid = [max_volume * i / 20.0 for i in range(21)]
    revenue_curve = [v * DAYS_PER_MONTH * price for v in volume_grid]
    cost_curve = [fixed + v * DAYS_PER_MONTH * price * eco["variable_cost_ratio"] for v in volume_grid]

    return {
        "reachable": reachable,
        "avg_item_price": price,
        "current_daily_orders": round(daily, 2),
        "breakeven_daily_orders": round(be_daily_orders, 2),
        "breakeven_monthly_orders": round(be_monthly_orders, 2),
        "breakeven_daily_revenue": round(be_daily_revenue, 2),
        "breakeven_monthly_revenue": round(be_monthly_revenue, 2),
        "margin_of_safety_pct": round(margin_of_safety, 2),
        "monthly_fixed_costs": round(fixed, 2),
        "contribution_per_order": round(cpo, 2),
        "variable_cost_ratio": round(eco["variable_cost_ratio"], 4),
        "scenarios": scenarios,
        "volume_grid": [round(v, 2) for v in volume_grid],
        "revenue_curve": [round(v, 2) for v in revenue_curve],
        "cost_curve": [round(v, 2) for v in cost_curve],
    }


def category_contribution_analysis(project: Project, daily_orders: float,
                                   avg_item_price: float) -> List[Dict[str, Any]]:
    """Unit contribution of each category, with proportion-weighted contribution."""
    eco = build_economics(project, daily_orders, avg_item_price)
    base_unit = eco["avg_item_price"] * eco["contribution_margin_ratio"]
    total = sum(project.categories.values())
    rows: List[Dict[str, Any]] = []
    for name, ratio in project.categories.items():
        influence = CATEGORY_INFLUENCE_FACTORS.get(name, 1.0)
        unit = base_unit * influence
        share = ratio / total if total > 0 else 0.0
        rows.append({
            "category": name,
            "proportion": ratio,
            "influence_factor": influence,
            "unit_contribution": unit,
            "weighted_contribution": unit * share,
        })
    return rows


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    eco = build_economics(project, prediction["predicted_daily_orders"], prediction["avg_item_price"])
    return float(eco["monthly_net_profit"])


def _build_suggestions(project: Project, eco: Dict[str, Any], payback: float,
                       impacts: List[Tuple[str, float]]) -> List[str]:
    pool: List[Tuple[int, str]] = []
    revenue = eco["monthly_revenue"]
    ingredient = eco["ingredient_cost_ratio_effective"]
    channel = eco["commission_ratio"] + eco["platform_fee_ratio_effective"]

    if ingredient > 0.32:
        pool.append((1, f"Ingredient cost ratio is {ingredient:.1%}, above the ~30% benchmark: "
                        "negotiate bulk purchasing tiers with suppliers and standardise portion sizes."))
    if channel > 0.20:
        pool.append((1, f"Channel costs (commission and platform fees) take {channel:.1%} of revenue: "
                        "promote direct ordering and membership to reduce third-party dependence."))
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.25:
            pool.append((2, f"Labor takes {labor_ratio:.1%} of revenue: align staffing with the "
                            "hourly demand curve and cross-train staff for peak periods."))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.10:
            pool.append((2, f"Rent takes {rent_ratio:.1%} of revenue: renegotiate the lease or "
                            "consider a smaller footprint."))
    if project.conversion_rate < 0.60:
        pool.append((2, f"Order conversion rate of {project.conversion_rate:.0%} is below the ~60% "
                        "benchmark: improve menu photos, combo offers and online storefront quality."))
    if eco["monthly_net_profit"] <= 0:
        pool.append((1, "The store is loss-making at the current volume: raise order volume toward "
                        "break-even or reduce fixed costs."))
    elif payback > 18:
        pool.append((2, f"Payback of {payback:.1f} months exceeds the ~18-month benchmark: review "
                        "initial investment and fixed cost commitments."))
    if impacts:
        top = impacts[0][0]
        pool.append((1, f"Parameter '{top}' has the largest impact on monthly net profit: set up "
                        "weekly monitoring and a contingency plan for it."))

    pool.sort(key=lambda item: item[0])
    generic = [
        (3, "Track average daily orders against the break-even volume every week and adjust staffing accordingly."),
        (4, "Review the category mix and push high-contribution categories with promotions rather than subsidies."),
        (5, "Use platform subsidy campaigns only when the elasticity-driven volume gain outweighs the price concession."),
    ]
    combined = pool + generic
    return [text for _, text in combined[:5]]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Sensitivity ranking of parameters (+10% change) and improvement suggestions.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list of (parameter name, degree of impact) sorted by impact desc}
    """
    base_net = _net_profit_for(project)
    impacts: List[Tuple[str, float]] = []
    for name in SENSITIVITY_PARAMETERS:
        value = float(getattr(project, name))
        changed_value = value * 1.1
        changed = dataclasses.replace(project, **{name: changed_value})
        new_net = _net_profit_for(changed)
        impact = abs(new_net - base_net) / max(abs(base_net), 1.0)
        impacts.append((name, round(impact, 4)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    if "predicted_daily_orders" in analysis_results and "avg_item_price" in analysis_results:
        daily = float(analysis_results["predicted_daily_orders"])
        price = float(analysis_results["avg_item_price"])
    else:
        prediction = predict_daily_orders(project)
        daily = prediction["predicted_daily_orders"]
        price = prediction["avg_item_price"]
    eco = build_economics(project, daily, price)
    payback = calculate_payback_months(project.initial_investment, eco["monthly_net_profit"])

    return {
        "suggestions": _build_suggestions(project, eco, payback, impacts),
        "sensitivity_analysis": impacts,
    }
