"""Cost structure, contribution margin, break-even, sensitivity and suggestions."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import List, Tuple

from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# Tiered cost structures: (threshold, discount)
INGREDIENT_TIERS = [(500, 0.08), (300, 0.05), (150, 0.02)]   # daily orders -> bulk discount
PLATFORM_FEE_TIERS = [(9000, 0.10)]                           # monthly orders -> delivery subsidy

# All profit-affecting parameters, in the fixed order in which they are entered.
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
    "initial_investment",
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
]


def _tier_discount(value: float, tiers) -> float:
    for threshold, discount in sorted(tiers, key=lambda t: t[0], reverse=True):
        if value >= threshold:
            return discount
    return 0.0


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get(
        "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))

    monthly_orders = orders * DAYS_PER_MONTH
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - _tier_discount(orders, INGREDIENT_TIERS))
    platform_rate = project.platform_fee_rate * (1.0 - _tier_discount(monthly_orders, PLATFORM_FEE_TIERS))
    packaging_rate = project.packaging_cost_ratio
    commission_rate = project.commission_rate

    monthly_revenue = monthly_orders * price
    cost_breakdown = {
        "ingredients": monthly_revenue * ingredient_rate,
        "packaging": monthly_revenue * packaging_rate,
        "commission": monthly_revenue * commission_rate,
        "platform_fee": monthly_revenue * platform_rate,
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": float(project.initial_investment) / DEPRECIATION_MONTHS,
    }
    variable_cost = sum(cost_breakdown[k] for k in ("ingredients", "packaging", "commission", "platform_fee"))
    fixed_costs = sum(cost_breakdown[k] for k in ("rent", "labor", "marketing", "depreciation"))
    variable_ratio = ingredient_rate + packaging_rate + commission_rate + platform_rate

    contribution_per_order = price * (1.0 - variable_ratio)
    total_contribution = monthly_revenue - variable_cost
    net_profit = total_contribution - fixed_costs

    if monthly_revenue > 0:
        gross_margin = (monthly_revenue - cost_breakdown["ingredients"] - cost_breakdown["packaging"]) / monthly_revenue
        net_margin = net_profit / monthly_revenue
    else:
        gross_margin = 0.0
        net_margin = 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = float(project.initial_investment) / net_profit
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even = fixed_costs / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even = float("inf")

    if math.isfinite(break_even) and orders > 0:
        margin_of_safety = (orders - break_even) / orders
    else:
        margin_of_safety = 0.0

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "net_profit_margin": net_margin,
        "monthly_revenue": monthly_revenue,
        "monthly_orders": monthly_orders,
        "variable_cost_ratio": variable_ratio,
        "contribution_per_order": contribution_per_order,
        "fixed_costs_monthly": fixed_costs,
        "break_even_daily_orders": break_even,
        "margin_of_safety": margin_of_safety,
        "cost_breakdown": cost_breakdown,
    }


def _evaluate(project: Project) -> dict:
    prediction = predict_daily_orders(project)
    return analyze_costs_and_profits(project, prediction)


def _build_suggestions(project: Project, results: dict) -> List[str]:
    candidates: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    breakdown = results.get("cost_breakdown", {})
    if revenue > 0:
        ing_share = breakdown.get("ingredients", 0.0) / revenue
        rent_share = breakdown.get("rent", 0.0) / revenue
        labor_share = breakdown.get("labor", 0.0) / revenue
        channel_share = (breakdown.get("commission", 0.0) + breakdown.get("platform_fee", 0.0)) / revenue
        marketing_share = breakdown.get("marketing", 0.0) / revenue
        if ing_share > 0.33:
            candidates.append(
                f"Ingredient costs take {ing_share:.1%} of revenue; negotiate bulk-purchase tiers and "
                "tighten portioning and waste control toward the 28%-33% range.")
        if rent_share > 0.12:
            candidates.append(
                f"Rent takes {rent_share:.1%} of revenue (benchmark about 12% or less); renegotiate lease "
                "terms or relocate to a lower-cost area.")
        if labor_share > 0.25:
            candidates.append(
                f"Labor takes {labor_share:.1%} of revenue; align shift scheduling with the weekday, "
                "weekend and holiday demand curves.")
        if channel_share > 0.25:
            candidates.append(
                f"Commissions and platform fees take {channel_share:.1%} of revenue; move repeat customers "
                "to private channels such as a mini-program or membership.")
        if marketing_share > 0.08:
            candidates.append(
                f"Marketing takes {marketing_share:.1%} of revenue; shift spending toward channels with "
                "measurable order conversion.")

    if project.conversion_rate < 0.25:
        candidates.append(
            f"Conversion rate {project.conversion_rate:.0%} is below benchmark; improve menu presentation "
            "and pricing to lift in-store and order conversion.")

    payback = results.get("payback_period_months", float("inf"))
    if not math.isfinite(payback) or payback > 24:
        candidates.append(
            "Payback exceeds 24 months; reduce fixed costs or raise daily orders before committing "
            "the initial investment.")

    break_even = results.get("break_even_daily_orders", float("inf"))
    orders = results.get("predicted_daily_orders", 0.0)
    if math.isfinite(break_even) and orders < break_even * 1.2:
        candidates.append(
            f"Forecast orders ({orders:.0f}/day) are within 20% of break-even ({break_even:.0f}/day); "
            "build a volume buffer through campaigns and category mix.")

    padding = [
        "Review the category mix toward a balanced structure to lift the category match score.",
        "Test a platform subsidy rate near 5% and track price elasticity before increasing it.",
        "Monitor monthly net profit against the break-even volume every month.",
        "Use the weekday, weekend and holiday curves to plan inventory and staffing.",
    ]
    result = candidates[:5]
    for text in padding:
        if len(result) >= 3:
            break
        result.append(text)
    return result[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Impact of a +10% change in each profit-affecting parameter on net profit.

    ``sensitivity_analysis`` is the factor ranking by degree of impact (largest first).
    ``sensitivity_parameter_order`` lists the same factors in the fixed parameter-entry order.
    """
    if "net_profit" in analysis_results:
        base = float(analysis_results["net_profit"])
    else:
        base = float(_evaluate(project)["net_profit"])
    denom = max(abs(base), 1.0)

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        current = float(getattr(project, factor))
        perturbed = current * 1.1 if current != 0 else 0.01
        try:
            changed = replace(project, **{factor: perturbed})
            new_profit = float(_evaluate(changed)["net_profit"])
        except (ValueError, ZeroDivisionError):
            new_profit = base
        impact = abs(new_profit - base) / denom
        impacts.append((factor, float(impact)))

    ranking = sorted(impacts, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
        "sensitivity_ranking": list(ranking),
        "sensitivity_parameter_order": list(impacts),
        "base_net_profit": base,
    }
