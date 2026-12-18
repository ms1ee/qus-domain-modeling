"""Cost structure, profit, break-even, sensitivity and suggestion analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project, normalize_categories
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
EQUIPMENT_SHARE_OF_INVESTMENT = 0.4
DEPRECIATION_MONTHS = 36
INGREDIENT_DISCOUNT_TIERS: Tuple[Tuple[float, float], ...] = ((400000.0, 0.06), (200000.0, 0.03))
PLATFORM_REBATE_TIERS: Tuple[Tuple[float, float], ...] = ((12000.0, 0.02), (6000.0, 0.01))
SENSITIVITY_STEP = 0.10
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
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _tier_rate(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    for threshold, rate in tiers:
        if value >= threshold:
            return rate
    return 0.0


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute monthly revenue, cost structure, contribution, break-even and payback."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(prediction_results["customer_unit_price"])
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    ingredient_discount = _tier_rate(revenue, INGREDIENT_DISCOUNT_TIERS)
    platform_rebate = _tier_rate(monthly_orders, PLATFORM_REBATE_TIERS)

    ingredient_cost = revenue * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_cost = revenue * project.packaging_cost_ratio
    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = _safe_div(gross_profit, revenue)

    commission_cost = revenue * project.commission_rate
    platform_fee_cost = revenue * max(0.0, project.platform_fee_rate - platform_rebate)

    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost
    variable_ratio = _safe_div(variable_costs, revenue)
    contribution = revenue - variable_costs
    contribution_ratio = _safe_div(contribution, revenue)

    depreciation = project.initial_investment * EQUIPMENT_SHARE_OF_INVESTMENT / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    total_fixed = sum(fixed_costs.values())
    net_profit = contribution - total_fixed

    unit_contribution = unit_price * contribution_ratio
    if contribution_ratio > 0 and unit_price > 0:
        break_even_revenue = total_fixed / contribution_ratio
        break_even_orders = break_even_revenue / (unit_price * DAYS_PER_MONTH)
    else:
        break_even_revenue = math.inf
        break_even_orders = math.inf
    safety_margin = _safe_div(daily_orders, break_even_orders) if math.isfinite(break_even_orders) else 0.0

    if net_profit > 0:
        payback = project.initial_investment / net_profit if project.initial_investment > 0 else 0.0
    else:
        payback = math.inf

    normalized = normalize_categories(project.categories)
    category_unit_contribution = {
        name: unit_price * ratio * contribution_ratio for name, ratio in normalized.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "list_price": project.avg_item_price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_discount": ingredient_discount,
        "platform_rebate": platform_rebate,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "variable_costs": variable_costs,
        "variable_cost_ratio": variable_ratio,
        "contribution_margin": contribution,
        "contribution_margin_ratio": contribution_ratio,
        "unit_contribution": unit_contribution,
        "category_unit_contribution": category_unit_contribution,
        "fixed_costs": fixed_costs,
        "total_fixed_costs": total_fixed,
        "net_profit": net_profit,
        "break_even_monthly_revenue": break_even_revenue,
        "break_even_daily_orders": break_even_orders,
        "safety_margin_ratio": safety_margin,
        "payback_period_months": payback,
        "initial_investment": project.initial_investment,
        "in_store_conversion": float(prediction_results["in_store_conversion"]),
        "forecast": dict(prediction_results),
    }


def _run_model(project: Project) -> Dict[str, Any]:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _build_suggestions(project: Project, results: Dict[str, Any]) -> List[str]:
    revenue = float(results["monthly_revenue"])
    if revenue <= 0:
        return ["No revenue is forecast: verify daily customers, conversion rate and category inputs."]

    issues: List[Tuple[float, str]] = []

    def flag(score: float, message: str) -> None:
        if score > 0:
            issues.append((score, message))

    ingredient_share = results["ingredient_cost"] / revenue
    flag(
        (ingredient_share - 0.35) / 0.35,
        f"Ingredient cost is {ingredient_share:.1%} of revenue (benchmark <= 35%): renegotiate supplier "
        "contracts, use bulk purchasing and tighten portion control.",
    )
    packaging_share = results["packaging_cost"] / revenue
    flag(
        (packaging_share - 0.06) / 0.06,
        f"Packaging cost is {packaging_share:.1%} of revenue (benchmark <= 6%): standardize packaging "
        "and reduce single-use items.",
    )
    rent_share = project.monthly_rent / revenue
    flag(
        (rent_share - 0.12) / 0.12,
        f"Rent is {rent_share:.1%} of revenue (benchmark <= 12%): review lease terms or consider a "
        "location with stronger traffic.",
    )
    labor_share = project.monthly_labor_cost / revenue
    flag(
        (labor_share - 0.25) / 0.25,
        f"Core labor is {labor_share:.1%} of revenue (benchmark <= 25%): optimize shift scheduling "
        "and cross-train staff for peak hours.",
    )
    marketing_share = project.monthly_marketing_cost / revenue
    flag(
        (marketing_share - 0.05) / 0.05,
        f"Marketing spend is {marketing_share:.1%} of revenue (benchmark <= 5%): focus promotions on "
        "high-return channels.",
    )
    channel_share = (results["commission_cost"] + results["platform_fee_cost"]) / revenue
    flag(
        (channel_share - 0.10) / 0.10,
        f"Commission and platform fees take {channel_share:.1%} of revenue (benchmark <= 10%): push "
        "direct ordering channels and renegotiate platform terms.",
    )
    conversion = float(results["in_store_conversion"])
    flag(
        (0.25 - conversion) / 0.25,
        f"In-store conversion is {conversion:.1%} (benchmark >= 25%): improve menu presentation and "
        "category mix to lift conversion.",
    )
    safety = float(results["safety_margin_ratio"])
    flag(
        (1.2 - safety) / 1.2,
        f"Forecast orders exceed break-even by only {max(0.0, safety - 1.0):.1%}: build a buffer through "
        "traffic growth or fixed-cost reduction.",
    )
    payback = float(results["payback_period_months"])
    if math.isinf(payback):
        flag(1.0, "The investment never pays back under current assumptions: revisit pricing, costs and volume.")
    elif payback > 24:
        flag(
            (payback - 24) / 24,
            f"Payback period is {payback:.1f} months (benchmark <= 24): reduce initial investment or raise profit.",
        )
    if float(results["net_profit"]) <= 0:
        flag(1.0, "Monthly net profit is not positive: prioritize fixed-cost reduction and pricing review.")

    issues.sort(key=lambda item: item[0], reverse=True)
    if not issues:
        return ["All key metrics are within industry benchmarks; keep monitoring monthly."]
    count = min(3, len(issues))
    return [message for _, message in issues[:count]]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank factors by monthly net profit impact of a +10% change and suggest improvements."""
    if "monthly_revenue" in analysis_results and "net_profit" in analysis_results:
        results = dict(analysis_results)
    else:
        results = _run_model(project)
    base_profit = float(results["net_profit"])

    sensitivity: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        changed = replace(project, **{factor: original * (1.0 + SENSITIVITY_STEP)})
        delta = float(_run_model(changed)["net_profit"]) - base_profit
        sensitivity.append((factor, delta))
    sensitivity.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(project, results),
        "sensitivity_analysis": sensitivity,
    }
