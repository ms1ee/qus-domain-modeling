"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Sequence, Tuple

from ..core.benchmarks import get_benchmark
from ..core.project_models import OPERATING_DAYS_PER_MONTH, CostTier, Project
from .prediction_engine import predict_daily_orders

DEFAULT_COST_TIERS: Tuple[CostTier, ...] = (
    CostTier(threshold_volume=3000, discount_rate=0.0, subsidy_amount=0.0),
    CostTier(threshold_volume=6000, discount_rate=0.03, subsidy_amount=0.0),
    CostTier(threshold_volume=9000, discount_rate=0.05, subsidy_amount=1500.0),
)

SENSITIVITY_PARAMETERS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
SENSITIVITY_SHIFT = 0.10
NOT_APPLICABLE = -1.0


def select_cost_tier(monthly_orders: float, tiers: Sequence[CostTier] = DEFAULT_COST_TIERS) -> CostTier:
    """Return the highest cost tier whose threshold has been reached."""
    ordered = sorted(tiers, key=lambda tier: tier.threshold_volume)
    chosen = ordered[0]
    for tier in ordered:
        if monthly_orders >= tier.threshold_volume:
            chosen = tier
    return chosen


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _payback_period(initial_investment: float, net_profit: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit <= 0:
        return NOT_APPLICABLE
    return initial_investment / net_profit


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Analyse costs, contribution margin, profit, payback and break-even.

    No returned value is None. A payback period or break-even value that cannot
    be reached is reported as -1.0.
    """
    daily_orders = float(prediction_results["predicted_daily_orders"])
    unit_price = float(
        prediction_results.get(
            "customer_unit_price",
            project.avg_item_price * (1.0 - project.subsidy_rate),
        )
    )
    monthly_orders = daily_orders * OPERATING_DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price

    tier = select_cost_tier(monthly_orders)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - tier.discount_rate)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    platform_ratio = project.platform_fee_rate
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio
    contribution_ratio = 1.0 - variable_ratio

    ingredient_cost = monthly_revenue * ingredient_ratio
    packaging_cost = monthly_revenue * packaging_ratio
    commission_cost = monthly_revenue * commission_ratio
    platform_cost = monthly_revenue * platform_ratio
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_cost

    depreciation = (
        project.equipment_cost / project.depreciation_period_months
        if project.depreciation_period_months > 0
        else 0.0
    )
    fixed_costs = (
        project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost + depreciation
    )
    subsidy_income = tier.subsidy_amount

    gross_profit = monthly_revenue - ingredient_cost - packaging_cost
    gross_profit_margin = _safe_ratio(gross_profit, monthly_revenue)
    net_profit = monthly_revenue - variable_costs - fixed_costs + subsidy_income
    payback_months = _payback_period(project.initial_investment, net_profit)

    unit_contribution = unit_price * contribution_ratio
    net_fixed = fixed_costs - subsidy_income
    if contribution_ratio > 0:
        break_even_revenue = max(net_fixed, 0.0) / contribution_ratio
    else:
        break_even_revenue = NOT_APPLICABLE
    if break_even_revenue >= 0 and unit_price > 0:
        break_even_daily_orders = break_even_revenue / (unit_price * OPERATING_DAYS_PER_MONTH)
    else:
        break_even_daily_orders = NOT_APPLICABLE

    total_category_ratio = sum(project.categories.values()) or 1.0
    category_contribution = {
        name: unit_contribution * ratio / total_category_ratio
        for name, ratio in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback_months,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "variable_cost_ratio": variable_ratio,
        "contribution_margin_ratio": contribution_ratio,
        "unit_contribution": unit_contribution,
        "unit_ingredient_cost": unit_price * ingredient_ratio,
        "unit_packaging_cost": unit_price * packaging_ratio,
        "unit_commission_cost": unit_price * commission_ratio,
        "unit_platform_fee": unit_price * platform_ratio,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_cost,
        "variable_costs": variable_costs,
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": depreciation,
        "monthly_fixed_costs": fixed_costs,
        "subsidy_income": subsidy_income,
        "gross_profit": gross_profit,
        "cost_tier_threshold": tier.threshold_volume,
        "cost_tier_discount_rate": tier.discount_rate,
        "break_even_daily_orders": break_even_daily_orders,
        "break_even_monthly_revenue": break_even_revenue,
        "category_unit_contribution": category_contribution,
        "is_profitable": net_profit > 0,
    }


def _evaluate_project(project: Project) -> Dict[str, Any]:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _variant(project: Project, attribute: str, value: float) -> Project:
    clone = copy.copy(project)
    setattr(clone, attribute, value)
    return clone


def _build_suggestions(project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]) -> List[str]:
    problems: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    payback = float(results.get("payback_period_months", NOT_APPLICABLE))
    monthly_orders = float(results.get("monthly_orders", 0.0))

    margin_bench = get_benchmark("gross_profit_margin")
    if margin_bench and gross_margin < margin_bench.min_value:
        problems.append(
            f"Gross margin of {gross_margin:.1%} is below the {margin_bench.min_value:.0%} benchmark: "
            "renegotiate supplier prices and tighten portion control."
        )
    if project.ingredient_cost_ratio > 0.35:
        problems.append(
            f"Ingredient cost ratio of {project.ingredient_cost_ratio:.1%} is high: "
            "consolidate purchasing to qualify for bulk discount tiers."
        )
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > 0.12:
            problems.append(
                f"Rent takes {rent_ratio:.1%} of revenue: review lease terms or prioritise higher-traffic sites."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > 0.30:
            problems.append(
                f"Labour takes {labor_ratio:.1%} of revenue: align shift scheduling with the demand curve."
            )
    channel_cost = project.commission_rate + project.platform_fee_rate
    if channel_cost > 0.20:
        problems.append(
            f"Platform commission and fees total {channel_cost:.1%}: grow direct-ordering channels to reduce dependence."
        )
    if payback < 0 or payback > 24:
        problems.append(
            "Payback period exceeds 24 months: focus on volume growth and fixed-cost reduction."
        )
    upcoming = [tier for tier in DEFAULT_COST_TIERS if tier.threshold_volume > monthly_orders]
    if upcoming:
        next_tier = min(upcoming, key=lambda tier: tier.threshold_volume)
        gap = next_tier.threshold_volume - monthly_orders
        problems.append(
            f"Lifting monthly orders by about {gap:.0f} to {next_tier.threshold_volume} unlocks the next "
            "ingredient discount and delivery subsidy tier."
        )
    for name, impact in ranking[:2]:
        problems.append(
            f"'{name}' is a leading profit lever ({impact:.1%} net-profit swing for a 10% change): "
            "monitor it closely and secure favourable terms."
        )

    generic = [
        "Launch bundled combo meals to lift the average customer unit price.",
        "Schedule staffing around the weekday, weekend and holiday volume curves to cut idle labour.",
        "Diversify the category mix to strengthen in-store conversion.",
    ]
    return (problems + generic)[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by impact on net profit and generate improvement suggestions.

    Each parameter is shifted by +/-10%; impact is the net-profit swing relative to
    the base net profit. Returns {"suggestions": [...3-5 strings],
    "sensitivity_analysis": [(factor name, impact float), ...] sorted by impact}.
    """
    base_profit = float(analysis_results.get("net_profit", _evaluate_project(project)["net_profit"]))
    denominator = max(abs(base_profit), 1.0)

    ranking: List[Tuple[str, float]] = []
    for attribute in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(project, attribute))
        if base_value == 0.0:
            impact = 0.0
        else:
            up_profit = _evaluate_project(
                _variant(project, attribute, base_value * (1.0 + SENSITIVITY_SHIFT))
            )["net_profit"]
            down_profit = _evaluate_project(
                _variant(project, attribute, base_value * (1.0 - SENSITIVITY_SHIFT))
            )["net_profit"]
            impact = abs(up_profit - down_profit) / denominator
        ranking.append((attribute, round(float(impact), 4)))

    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
