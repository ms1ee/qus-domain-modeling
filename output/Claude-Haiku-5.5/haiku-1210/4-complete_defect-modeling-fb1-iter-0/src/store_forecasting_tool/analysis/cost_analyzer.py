"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from .prediction_engine import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
NEVER_BREAK_EVEN = 99999.0
PERTURBATION = 0.10

SENSITIVITY_FACTORS = [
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
]


@dataclass
class TieredCostRule:
    """A volume-based cost tier: rate reduction applies at or above threshold."""

    threshold: float
    discount_rate: float
    rule_description: str


# Ingredient bulk-purchase discounts (daily order thresholds).
INGREDIENT_TIERS = [
    TieredCostRule(300, 0.03, "Bulk ingredient purchasing: 3% discount at >= 300 orders/day"),
    TieredCostRule(600, 0.06, "Bulk ingredient purchasing: 6% discount at >= 600 orders/day"),
]

# Delivery platform fee subsidies (daily order thresholds).
DELIVERY_SUBSIDY_TIERS = [
    TieredCostRule(200, 0.01, "Delivery subsidy: 1 point platform fee reduction at >= 200 orders/day"),
    TieredCostRule(400, 0.02, "Delivery subsidy: 2 point platform fee reduction at >= 400 orders/day"),
]


def _tier_rate(tiers: List[TieredCostRule], daily_orders: float) -> float:
    rate = 0.0
    for tier in tiers:
        if daily_orders >= tier.threshold:
            rate = tier.discount_rate
    return rate


def _financials(project: Project, daily_orders: float, price: float) -> Dict[str, float]:
    """Compute unit and monthly financial figures for a given order volume."""
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - _tier_rate(INGREDIENT_TIERS, daily_orders))
    platform_rate = max(0.0, project.platform_fee_rate - _tier_rate(DELIVERY_SUBSIDY_TIERS, daily_orders))
    packaging_rate = project.packaging_cost_ratio
    commission = project.commission_rate
    variable_rate = ingredient_rate + packaging_rate + commission + platform_rate

    unit_variable = price * variable_rate
    unit_contribution = price - unit_variable
    cm_ratio = unit_contribution / price if price > 0 else 0.0

    daily_revenue = daily_orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH
    depreciation = project.initial_investment / DEPRECIATION_MONTHS

    variable_costs = {
        "ingredient": monthly_revenue * ingredient_rate,
        "packaging": monthly_revenue * packaging_rate,
        "commission": monthly_revenue * commission,
        "platform_fee": monthly_revenue * platform_rate,
    }
    fixed_costs = {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
    }
    monthly_variable = sum(variable_costs.values())
    monthly_fixed = sum(fixed_costs.values())
    monthly_net = monthly_revenue - monthly_variable - monthly_fixed

    gross_margin = 1.0 - (ingredient_rate + packaging_rate) if price > 0 else 0.0

    # Payback uses cash flow: depreciation is non-cash and added back.
    monthly_cash = monthly_net + depreciation
    if project.initial_investment <= 0:
        payback = 0.0
    elif monthly_cash > 0:
        payback = project.initial_investment / monthly_cash
    else:
        payback = NEVER_PAYBACK_MONTHS

    if unit_contribution > 0:
        break_even = monthly_fixed / (DAYS_PER_MONTH * unit_contribution)
    else:
        break_even = NEVER_BREAK_EVEN

    return {
        "unit_variable": unit_variable,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": cm_ratio,
        "daily_revenue": daily_revenue,
        "monthly_revenue": monthly_revenue,
        "monthly_variable": monthly_variable,
        "monthly_fixed": monthly_fixed,
        "monthly_net": monthly_net,
        "gross_margin": gross_margin,
        "payback": payback,
        "break_even": break_even,
        "variable_rate": variable_rate,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "monthly_orders": daily_orders * DAYS_PER_MONTH,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze costs, contribution margin, profit and payback for a forecast."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    subsidy = float(prediction_results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
    elasticity = float(prediction_results.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
    category_factor = float(
        prediction_results.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
    )
    price = project.avg_item_price * (1.0 - subsidy)

    fin = _financials(project, daily_orders, price)

    total_share = sum(project.categories.values()) or 1.0
    category_contribution = {
        name: round(fin["monthly_orders"] * (ratio / total_share) * fin["unit_contribution"], 2)
        for name, ratio in project.categories.items()
    }

    cost_breakdown = {key: round(value, 2) for key, value in {
        **fin["variable_costs"], **fin["fixed_costs"]}.items()}

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "avg_item_price": round(price, 2),
        "gross_profit_margin": round(fin["gross_margin"], 4),
        "net_profit": round(fin["monthly_net"], 2),
        "payback_period_months": round(fin["payback"], 2),
        "daily_revenue": round(fin["daily_revenue"], 2),
        "monthly_revenue": round(fin["monthly_revenue"], 2),
        "monthly_variable_costs": round(fin["monthly_variable"], 2),
        "monthly_fixed_costs": round(fin["monthly_fixed"], 2),
        "unit_variable_cost": round(fin["unit_variable"], 4),
        "unit_contribution": round(fin["unit_contribution"], 4),
        "contribution_margin_ratio": round(fin["contribution_margin_ratio"], 4),
        "break_even_daily_orders": round(fin["break_even"], 2),
        "cost_breakdown": cost_breakdown,
        "category_contribution": category_contribution,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence_factor": category_factor,
        "demand_curves": prediction_results.get("demand_curves", {}),
        "day_type_multipliers": prediction_results.get("day_type_multipliers", {}),
    }


def _net_profit_for(project: Project, params: Dict[str, float]) -> float:
    prediction = predict_with_parameters(project, **params)
    return analyze_costs_and_profits(project, prediction)["net_profit"]


def _suggestions(project: Project, results: Dict[str, Any], sensitivity: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = results["monthly_revenue"]
    payback = results["payback_period_months"]

    if results["net_profit"] < 0:
        suggestions.append("Monthly net profit is negative: review fixed costs and pricing before opening.")
    if payback >= NEVER_PAYBACK_MONTHS:
        suggestions.append("The store never pays back under current assumptions; revise the business model.")
    elif payback > 36:
        suggestions.append(f"Payback period is {payback:.1f} months, above the 36-month benchmark.")
    if results["predicted_daily_orders"] < results["break_even_daily_orders"]:
        suggestions.append(
            "Forecast daily orders are below the break-even volume "
            f"({results['break_even_daily_orders']:.1f} orders/day)."
        )
    if project.ingredient_cost_ratio > 0.38:
        suggestions.append("Ingredient cost ratio exceeds 38%; renegotiate supplier contracts or tighten portioning.")
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        labor_ratio = project.monthly_labor_cost / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue
        if rent_ratio > 0.15:
            suggestions.append(f"Rent takes {rent_ratio:.1%} of revenue (target <= 15%); seek a cheaper location or lease.")
        if labor_ratio > 0.30:
            suggestions.append(f"Labor takes {labor_ratio:.1%} of revenue (target <= 30%); optimize staffing schedules.")
        if marketing_ratio > 0.08:
            suggestions.append(f"Marketing takes {marketing_ratio:.1%} of revenue (target <= 8%); refocus promotions.")
    if results.get("contribution_margin_ratio", 0) < 0.3:
        suggestions.append("Contribution margin is below 30%; review commission and platform fee structure.")
    if sensitivity:
        top_name, top_impact = sensitivity[0]
        suggestions.append(
            f"Most sensitive factor is '{top_name}' (impact {top_impact:.1%} for a 10% change); monitor it closely."
        )
    if not suggestions:
        suggestions.append("Store metrics are within benchmark ranges; maintain current operations.")
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by their impact on net profit and generate suggestions.

    Each factor is increased by 10%; the impact is the relative change in net
    profit. Returns ``{"suggestions": [...], "sensitivity_analysis": [(name, impact), ...]}``
    with the sensitivity list sorted from most to least impactful.
    """
    params = {
        "subsidy_rate": float(analysis_results.get("subsidy_rate", DEFAULT_SUBSIDY_RATE)),
        "price_elasticity": float(analysis_results.get("price_elasticity", DEFAULT_PRICE_ELASTICITY)),
        "category_influence_factor": float(
            analysis_results.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        ),
    }
    base_net = _net_profit_for(project, params)
    denominator = max(abs(base_net), 1.0)

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        value = getattr(project, factor)
        perturbed = replace(project, **{factor: value * (1.0 + PERTURBATION)})
        new_net = _net_profit_for(perturbed, params)
        impacts.append((factor, round(abs(new_net - base_net) / denominator, 4)))
    impacts.sort(key=lambda pair: pair[1], reverse=True)

    results = dict(analysis_results)
    if "net_profit" not in results:
        results.update(analyze_costs_and_profits(project, predict_with_parameters(project, **params)))
    return {
        "suggestions": _suggestions(project, results, impacts),
        "sensitivity_analysis": impacts,
    }
