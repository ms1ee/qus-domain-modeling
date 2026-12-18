"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS, DERIVED_BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
# Tiered ingredient purchasing discount: (monthly revenue threshold, cost multiplier).
INGREDIENT_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = ((200000.0, 0.94), (100000.0, 0.97))
# Delivery subsidy tier: platform fee reduced when daily orders reach the threshold.
DELIVERY_SUBSIDY_ORDER_THRESHOLD = 150.0
DELIVERY_SUBSIDY_FEE_REDUCTION = 0.20
SENSITIVITY_PERTURBATION = 0.10
KEY_FACTOR_COUNT = 5

# (label, Project attribute) in the fixed order parameters are entered.
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("Average item price", "avg_item_price"),
    ("Daily customers (traffic)", "daily_customers"),
    ("In-store conversion rate", "conversion_rate"),
    ("Platform subsidy rate", "platform_subsidy_rate"),
    ("Price elasticity coefficient", "price_elasticity"),
    ("Category influence factor", "category_influence_factor"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Initial investment", "initial_investment"),
)

GENERIC_SUGGESTIONS = (
    "Align staffing with the weekday / weekend / holiday fluctuation curve to cut idle labor hours on low-demand days.",
    "Review the category mix quarterly and test the category influence factor to lift the average order value.",
    "Track actual daily orders against the break-even volume every month and trigger promotions when orders fall short.",
)


def _is_finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _ingredient_multiplier(monthly_revenue: float) -> float:
    for threshold, multiplier in INGREDIENT_DISCOUNT_TIERS:
        if monthly_revenue >= threshold:
            return multiplier
    return 1.0


def calculate_cost_structure(project: Project, daily_orders: float, unit_price: float) -> Dict[str, Any]:
    """Split costs into variable (revenue-linked) and fixed (monthly) components, with tiers."""
    monthly_revenue = daily_orders * unit_price * DAYS_PER_MONTH
    ingredient_multiplier = _ingredient_multiplier(monthly_revenue)
    delivery_subsidy_applied = daily_orders >= DELIVERY_SUBSIDY_ORDER_THRESHOLD

    ratios = {
        "ingredient": project.ingredient_cost_ratio * ingredient_multiplier,
        "packaging": project.packaging_cost_ratio,
        "commission": project.commission_rate,
        "platform_fee": project.platform_fee_rate
        * ((1.0 - DELIVERY_SUBSIDY_FEE_REDUCTION) if delivery_subsidy_applied else 1.0),
    }
    variable_ratio = sum(ratios.values())
    variable_costs = {key: monthly_revenue * value for key, value in ratios.items()}

    depreciation = project.initial_investment / max(project.depreciation_months, 1)
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    return {
        "monthly_revenue": monthly_revenue,
        "variable_cost_ratio": variable_ratio,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "ingredient_multiplier": ingredient_multiplier,
        "delivery_subsidy_applied": delivery_subsidy_applied,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute monthly economics: margins, net profit, break-even and payback."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(
        prediction_results.get(
            "effective_item_price", project.avg_item_price * (1.0 - project.platform_subsidy_rate)
        )
    )
    structure = calculate_cost_structure(project, daily_orders, unit_price)
    monthly_revenue = structure["monthly_revenue"]
    variable_costs = structure["variable_costs"]
    fixed_costs = structure["fixed_costs"]
    variable_total = sum(variable_costs.values())
    fixed_total = sum(fixed_costs.values())

    gross_profit = monthly_revenue - variable_costs["ingredient"] - variable_costs["packaging"]
    gross_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - variable_total - fixed_total
    net_margin = net_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0

    variable_ratio = structure["variable_cost_ratio"]
    contribution_per_order = unit_price * (1.0 - variable_ratio)
    if contribution_per_order > 0:
        break_even_daily = fixed_total / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_daily = float("inf")
    break_even_revenue = break_even_daily * unit_price * DAYS_PER_MONTH if _is_finite(break_even_daily) else float("inf")
    if _is_finite(break_even_daily) and daily_orders > 0:
        margin_of_safety = (daily_orders - break_even_daily) / daily_orders * 100.0
    else:
        margin_of_safety = 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = float("inf")

    shares = project.normalized_categories()
    monthly_contribution = contribution_per_order * daily_orders * DAYS_PER_MONTH
    category_contribution = {name: monthly_contribution * share for name, share in shares.items()}
    unit_contribution_by_category = {name: contribution_per_order for name in shares}

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "monthly_revenue": monthly_revenue,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "variable_cost_ratio": variable_ratio,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "contribution_per_order": contribution_per_order,
        "unit_contribution_by_category": unit_contribution_by_category,
        "category_monthly_contribution": category_contribution,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "margin_of_safety": margin_of_safety,
        "ingredient_tier_multiplier": structure["ingredient_multiplier"],
        "delivery_subsidy_applied": structure["delivery_subsidy_applied"],
        "fluctuation_curve": prediction_results.get("fluctuation_curve", {}),
    }


def _build_suggestions(project: Project, results: Dict[str, Any], ranked: List[Dict[str, Any]]) -> List[str]:
    revenue = float(results.get("monthly_revenue", 0.0))
    candidates: List[str] = []
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        rent_ratio = project.monthly_rent / revenue
        marketing_ratio = project.monthly_marketing_cost / revenue
    else:
        labor_ratio = rent_ratio = marketing_ratio = 0.0
    gross_margin = float(results.get("gross_profit_margin", 0.0)) / 100.0

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"][1]:
        candidates.append(
            f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%}, above the 28%-38% benchmark: "
            "renegotiate supplier prices, standardize portioning and consolidate bulk purchasing "
            "to reach the discount tiers (monthly revenue of 100k and 200k CNY)."
        )
    if project.packaging_cost_ratio > BENCHMARKS["packaging_cost_ratio"][1]:
        candidates.append(
            f"Packaging cost ratio is {project.packaging_cost_ratio:.1%}: switch to standard "
            "container sizes and bulk packaging contracts."
        )
    if labor_ratio > DERIVED_BENCHMARKS["labor_cost_ratio"][1]:
        candidates.append(
            f"Labor cost is {labor_ratio:.1%} of revenue (benchmark 20%-30%): adjust shift scheduling "
            "to the weekday/weekend fluctuation curve and cross-train core staff."
        )
    if rent_ratio > DERIVED_BENCHMARKS["rent_cost_ratio"][1]:
        candidates.append(
            f"Rent is {rent_ratio:.1%} of revenue (benchmark 6%-12%): consider a lower-rent location "
            "or a rent-to-revenue clause in the lease."
        )
    if marketing_ratio > DERIVED_BENCHMARKS["marketing_cost_ratio"][1]:
        candidates.append(
            f"Marketing spend is {marketing_ratio:.1%} of revenue: shift spend toward high-conversion "
            "channels and measure return per promotion."
        )
    channel_cost = project.commission_rate + project.platform_fee_rate
    if channel_cost > 0.25:
        candidates.append(
            f"Delivery channel costs total {channel_cost:.1%} of revenue: promote direct ordering and "
            "member programs to reduce commission exposure."
        )
    if project.conversion_rate < BENCHMARKS["conversion_rate"][0]:
        candidates.append(
            f"In-store conversion is {project.conversion_rate:.1%}, below the 10% benchmark: "
            "improve storefront visibility, menu display and combo offers."
        )
    if gross_margin < DERIVED_BENCHMARKS["gross_profit_margin"][0] and revenue > 0:
        candidates.append(
            f"Gross profit margin is {gross_margin:.1%}, below the 55% benchmark: review menu pricing "
            "and reduce high-cost items."
        )
    payback = float(results.get("payback_period_months", 0.0))
    if not _is_finite(payback) or payback > 24:
        candidates.append(
            "Payback period exceeds 24 months: prioritize volume growth and cost reduction before "
            "additional capital expenditure."
        )
    break_even = float(results.get("break_even_daily_orders", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    if _is_finite(break_even) and predicted < break_even:
        candidates.append(
            f"Predicted orders ({predicted:.0f}/day) are below break-even ({break_even:.0f}/day): "
            "grow traffic and conversion before expanding operations."
        )
    if not results.get("delivery_subsidy_applied", False):
        candidates.append(
            f"Reach {DELIVERY_SUBSIDY_ORDER_THRESHOLD:.0f} orders/day to unlock the delivery fee "
            "reduction tier."
        )
    if ranked:
        top = ranked[0]
        candidates.append(
            f"Monitor '{top['factor']}' closely: it is the most sensitive profit driver "
            f"(a 10% change moves net profit by {top['abs_impact_pct']:.1f}%)."
        )

    unique: List[str] = []
    for text in candidates:
        if text not in unique:
            unique.append(text)
    for text in GENERIC_SUGGESTIONS:
        if len(unique) >= 3:
            break
        if text not in unique:
            unique.append(text)
    return unique[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Perturb each parameter by +10% and measure the change in monthly net profit.

    Returns:
        "sensitivity_analysis": list of (factor name, absolute % impact on net profit), ranked by impact;
        "key_factors": top factors (same pair format) listed in the fixed input order;
        "sensitivity_details": per-factor signed impact dicts;
        "suggestions": 3-5 data-driven improvement suggestions.
    """
    base_net = float(analysis_results["net_profit"])
    revenue_reference = float(analysis_results.get("monthly_revenue", 0.0))
    denominator = abs(base_net) if abs(base_net) > 1e-9 else max(revenue_reference, 1.0)

    details: List[Dict[str, Any]] = []
    for index, (label, field_name) in enumerate(SENSITIVITY_FACTORS):
        original = float(getattr(project, field_name))
        scenario = replace(project, **{field_name: original * (1.0 + SENSITIVITY_PERTURBATION)})
        scenario_prediction = predict_daily_orders(scenario)
        scenario_analysis = analyze_costs_and_profits(scenario, scenario_prediction)
        change_pct = (float(scenario_analysis["net_profit"]) - base_net) / denominator * 100.0
        details.append(
            {
                "index": index,
                "factor": label,
                "signed_impact_pct": change_pct,
                "abs_impact_pct": abs(change_pct),
            }
        )

    ranked = sorted(details, key=lambda d: d["abs_impact_pct"], reverse=True)
    sensitivity = [(d["factor"], d["abs_impact_pct"]) for d in ranked]
    top_factors = sorted(ranked[:KEY_FACTOR_COUNT], key=lambda d: d["index"])
    key_factors = [(d["factor"], d["abs_impact_pct"]) for d in top_factors]
    suggestions = _build_suggestions(project, analysis_results, ranked)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": sensitivity,
        "key_factors": key_factors,
        "sensitivity_details": details,
    }
