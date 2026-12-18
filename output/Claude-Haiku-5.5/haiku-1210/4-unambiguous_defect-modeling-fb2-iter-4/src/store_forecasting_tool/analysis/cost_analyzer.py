"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NEVER_PAYBACK_MONTHS = 999.0
INF = float("inf")
SENSITIVITY_SHIFT = 0.10
MAX_SUGGESTIONS = 5
SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
    "price_elasticity_coefficient",
    "category_influence_factor",
)


def _tier_discount(project: Project, monthly_revenue: float) -> float:
    """Ingredient discount for the highest cost tier reached by monthly revenue."""
    discount = 0.0
    for threshold, rate in sorted(project.cost_tiers):
        if monthly_revenue >= threshold:
            discount = float(rate)
    return discount


def _customer_unit_price(project: Project, prediction: Dict[str, Any]) -> float:
    if "customer_unit_price" in prediction:
        return float(prediction["customer_unit_price"])
    return project.avg_item_price * (1.0 - project.platform_subsidy_rate)


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, gross margin, net profit, break-even and payback.

    ``gross_profit_margin`` is expressed in percent of revenue.
    ``payback_period_months`` is ``NEVER_PAYBACK_MONTHS`` when the store is loss-making.
    """
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = _customer_unit_price(project, prediction_results)
    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    discount = _tier_discount(project, monthly_revenue)
    variable_ratios = {
        "ingredient": project.ingredient_cost_ratio * (1.0 - discount),
        "packaging": project.packaging_cost_ratio,
        "commission": project.commission_rate,
        "platform_fee": project.platform_fee_rate,
    }
    variable_costs = {name: monthly_revenue * ratio for name, ratio in variable_ratios.items()}
    variable_total = sum(variable_costs.values())

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
    }
    fixed_total = sum(fixed_costs.values())

    gross_profit = monthly_revenue - variable_costs["ingredient"] - variable_costs["packaging"]
    gross_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0
    contribution = monthly_revenue - variable_total
    net_profit = contribution - fixed_total

    variable_ratio_total = sum(variable_ratios.values())
    variable_per_order = price * variable_ratio_total
    contribution_per_order = price - variable_per_order
    contribution_ratio = 1.0 - variable_ratio_total

    if contribution_per_order > 0:
        break_even_orders = fixed_total / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_orders = INF
    if contribution_ratio > 0:
        break_even_revenue = fixed_total / contribution_ratio
    else:
        break_even_revenue = INF

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = project.initial_investment / net_profit
    else:
        payback = NEVER_PAYBACK_MONTHS

    if orders > 0 and math.isfinite(break_even_orders):
        safety_margin = (orders - break_even_orders) / orders
    else:
        safety_margin = 0.0

    category_contribution: Dict[str, float] = {}
    for name in project.categories:
        factor = project.category_price_factors.get(name, 1.0)
        category_contribution[name] = float(price * factor * contribution_ratio)

    return {
        "predicted_daily_orders": float(orders),
        "avg_item_price": float(price),
        "gross_profit_margin": float(gross_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "monthly_revenue": float(monthly_revenue),
        "monthly_gross_profit": float(gross_profit),
        "monthly_variable_costs_total": float(variable_total),
        "monthly_fixed_costs_total": float(fixed_total),
        "variable_cost_per_order": float(variable_per_order),
        "contribution_per_order": float(contribution_per_order),
        "contribution_margin_ratio": float(contribution_ratio),
        "tier_discount_rate": float(discount),
        "break_even_orders_per_day": float(break_even_orders),
        "break_even_revenue_monthly": float(break_even_revenue),
        "safety_margin_ratio": float(safety_margin),
        "cost_structure": {
            "fixed": {k: float(v) for k, v in fixed_costs.items()},
            "variable": {k: float(v) for k, v in variable_costs.items()},
        },
        "category_unit_contribution": category_contribution,
        "demand_curves": list(prediction_results.get("demand_curves", [])),
    }


def _net_profit_with(project: Project, factor: str, value: float) -> float:
    variant = copy.deepcopy(project)
    setattr(variant, factor, value)
    prediction = predict_daily_orders(variant)
    return analyze_costs_and_profits(variant, prediction)["net_profit"]


def _pretty(factor: str) -> str:
    return factor.replace("_", " ")


def _build_suggestions(project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    issues: List[Tuple[float, str]] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    orders = float(results.get("predicted_daily_orders", 0.0))

    if revenue <= 0:
        issues.append((10.0, "No revenue is forecast: review exposure, in-store conversion and order conversion assumptions."))
    else:
        gross_margin = float(results["gross_profit_margin"])
        if gross_margin < BENCHMARKS["gross_profit_margin"]:
            severity = min(10.0, BENCHMARKS["gross_profit_margin"] / max(gross_margin, 1.0))
            issues.append((severity, (
                f"Gross profit margin {gross_margin:.1f}% is below the "
                f"{BENCHMARKS['gross_profit_margin']:.0f}% benchmark: reduce ingredient cost "
                f"(current ratio {project.ingredient_cost_ratio:.1%}) or negotiate bulk purchasing tiers."
            )))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARKS["rent_ratio"]:
            issues.append((min(10.0, rent_ratio / BENCHMARKS["rent_ratio"]), (
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {BENCHMARKS['rent_ratio']:.0%}): "
                "renegotiate the lease or raise sales density."
            )))
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARKS["labor_ratio"]:
            issues.append((min(10.0, labor_ratio / BENCHMARKS["labor_ratio"]), (
                f"Core labor takes {labor_ratio:.1%} of revenue (benchmark {BENCHMARKS['labor_ratio']:.0%}): "
                "optimise staffing levels and peak-hour scheduling."
            )))
        marketing_ratio = project.monthly_marketing_cost / revenue
        if marketing_ratio > BENCHMARKS["marketing_ratio"]:
            issues.append((min(10.0, marketing_ratio / BENCHMARKS["marketing_ratio"]), (
                f"Marketing takes {marketing_ratio:.1%} of revenue (benchmark {BENCHMARKS['marketing_ratio']:.0%}): "
                "shift promotion spend towards higher-return channels."
            )))

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]:
        issues.append((project.ingredient_cost_ratio / BENCHMARKS["ingredient_cost_ratio"], (
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} exceeds the "
            f"{BENCHMARKS['ingredient_cost_ratio']:.0%} benchmark: tighten portioning and supplier pricing."
        )))
    if project.packaging_cost_ratio > BENCHMARKS["packaging_cost_ratio"]:
        issues.append((project.packaging_cost_ratio / BENCHMARKS["packaging_cost_ratio"], (
            f"Packaging cost ratio {project.packaging_cost_ratio:.1%} exceeds the "
            f"{BENCHMARKS['packaging_cost_ratio']:.0%} benchmark: standardise packaging specifications."
        )))
    if project.commission_rate > BENCHMARKS["commission_rate"]:
        issues.append((project.commission_rate / BENCHMARKS["commission_rate"], (
            f"Platform commission {project.commission_rate:.1%} exceeds the "
            f"{BENCHMARKS['commission_rate']:.0%} benchmark: negotiate commission terms with the platform."
        )))
    if project.conversion_rate < BENCHMARKS["conversion_rate"]:
        issues.append((BENCHMARKS["conversion_rate"] / max(project.conversion_rate, 0.01), (
            f"In-store conversion {project.conversion_rate:.1%} is below the "
            f"{BENCHMARKS['conversion_rate']:.0%} benchmark: improve menu presentation and store exposure."
        )))

    net_profit = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    if net_profit <= 0:
        issues.append((10.0, "The store is loss-making under current assumptions: cut fixed costs or raise order volume."))
    elif payback > BENCHMARKS["payback_months"]:
        issues.append((min(10.0, payback / BENCHMARKS["payback_months"]), (
            f"Payback period {payback:.1f} months exceeds the {BENCHMARKS['payback_months']:.0f}-month benchmark: "
            "reduce the initial investment or improve monthly net profit."
        )))

    break_even = float(results.get("break_even_orders_per_day", INF))
    if math.isfinite(break_even) and orders < break_even:
        issues.append((min(10.0, break_even / max(orders, 1e-6)), (
            f"Predicted orders of {orders:.1f}/day are below the break-even level of {break_even:.1f}/day."
        )))

    for factor, impact in ranking[:2]:
        issues.append((1.0, (
            f"Sensitivity: {_pretty(factor)} has a large effect on net profit "
            f"(a 10% change moves profit by about {impact:.2f}% of revenue); keep it under tight control."
        )))

    issues.sort(key=lambda item: item[0], reverse=True)
    limit = min(MAX_SUGGESTIONS, len(issues))
    if limit == 0:
        return ["Current assumptions meet all benchmarks; maintain operations and keep monitoring key metrics."]
    return [text for _, text in issues[:limit]]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by their impact on net profit and build improvement suggestions.

    Returns:
        {"suggestions": list[str],
         "sensitivity_analysis": list[(factor name, impact in % of monthly revenue)]}
        sorted by impact in descending order.
    """
    revenue_base = max(abs(float(analysis_results.get("monthly_revenue", 0.0))), 1.0)
    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            ranking.append((factor, 0.0))
            continue
        low = _net_profit_with(project, factor, base_value * (1.0 - SENSITIVITY_SHIFT))
        high = _net_profit_with(project, factor, base_value * (1.0 + SENSITIVITY_SHIFT))
        ranking.append((factor, abs(high - low) / revenue_base * 100.0))
    ranking.sort(key=lambda item: item[1], reverse=True)
    ranking = [(name, float(score)) for name, score in ranking]
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
