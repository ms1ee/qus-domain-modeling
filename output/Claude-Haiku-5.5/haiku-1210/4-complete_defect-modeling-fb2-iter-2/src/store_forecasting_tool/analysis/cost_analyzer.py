"""Cost structure, contribution margin, profit, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

from ..core.benchmarks import BENCHMARKS
from ..core.project_models import DAYS_PER_MONTH, DEPRECIATION_MONTHS, Project
from .prediction_engine import predict_daily_orders, unit_price_after_subsidy

NO_VALUE_SENTINEL = -1.0  # used when break-even or payback is never reached
SENSITIVITY_SHOCK = 0.10
SENSITIVE_PARAMETERS: List[str] = [
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "platform_subsidy_rate",
    "category_influence_factor",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
]
CAPPED_RATE_PARAMETERS = {
    "conversion_rate",
    "platform_subsidy_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
}


def _resolve_unit_price(project: Project, prediction_results: Dict[str, Any]) -> float:
    if "subsidy_adjusted_unit_price" in prediction_results:
        return float(prediction_results["subsidy_adjusted_unit_price"])
    return unit_price_after_subsidy(project)


def _tier_adjusted_rates(project: Project, monthly_orders: float) -> Tuple[float, float, List[str]]:
    ingredient = project.ingredient_cost_ratio
    platform_fee = project.platform_fee_rate
    applied: List[str] = []
    for rule in project.tiered_rules:
        if rule.discount_rate <= 0 or monthly_orders < rule.threshold:
            continue
        if rule.target == "ingredient":
            ingredient *= 1.0 - rule.discount_rate
        elif rule.target == "platform_fee":
            platform_fee *= 1.0 - rule.discount_rate
        else:
            continue
        applied.append(rule.rule_id)
    return ingredient, platform_fee, applied


def _payback_months(investment: float, monthly_net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return NO_VALUE_SENTINEL
    return investment / monthly_net_profit


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute unit economics, monthly profit, payback and break-even figures."""
    daily_orders = max(float(prediction_results.get("predicted_daily_orders", 0.0)), 0.0)
    price = _resolve_unit_price(project, prediction_results)
    monthly_orders = daily_orders * DAYS_PER_MONTH

    ingredient_rate, platform_rate, applied_rules = _tier_adjusted_rates(project, monthly_orders)
    ingredient_cost = price * ingredient_rate
    packaging_cost = price * project.packaging_cost_ratio
    commission_cost = price * project.commission_rate
    platform_fee = price * platform_rate

    variable_per_order = ingredient_cost + packaging_cost + commission_cost + platform_fee
    contribution_per_order = price - variable_per_order
    contribution_ratio = contribution_per_order / price if price > 0 else 0.0
    gross_profit_per_order = price - ingredient_cost - packaging_cost
    gross_margin = gross_profit_per_order / price if price > 0 else 0.0

    monthly_revenue = monthly_orders * price
    monthly_variable = monthly_orders * variable_per_order
    monthly_depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + monthly_depreciation
    )
    monthly_total_cost = monthly_variable + monthly_fixed
    net_profit = monthly_revenue - monthly_total_cost
    payback = _payback_months(project.initial_investment, net_profit)

    if contribution_per_order > 0:
        break_even_monthly_orders = monthly_fixed / contribution_per_order
        break_even_daily = break_even_monthly_orders / DAYS_PER_MONTH
        break_even_revenue = break_even_monthly_orders * price
    else:
        break_even_daily = NO_VALUE_SENTINEL
        break_even_revenue = NO_VALUE_SENTINEL

    total_share = sum(v for v in project.categories.values() if v > 0)
    monthly_contribution = monthly_revenue - monthly_variable
    contribution_by_category: Dict[str, Dict[str, float]] = {}
    for name, value in project.categories.items():
        share = value / total_share if total_share > 0 else 0.0
        contribution_by_category[name] = {
            "proportion": round(share, 4),
            "unit_contribution": round(contribution_per_order, 4),
            "monthly_contribution": round(monthly_contribution * share, 2),
        }

    return {
        "predicted_daily_orders": round(daily_orders, 4),
        "avg_item_price": round(price, 4),
        "gross_profit_margin": round(gross_margin, 4),
        "net_profit": round(net_profit, 2),
        "payback_period_months": round(payback, 2),
        "net_profit_period": "monthly",
        "monthly_orders": round(monthly_orders, 2),
        "days_per_month": DAYS_PER_MONTH,
        "ingredient_cost_per_order": round(ingredient_cost, 4),
        "packaging_cost_per_order": round(packaging_cost, 4),
        "commission_cost_per_order": round(commission_cost, 4),
        "platform_fee_per_order": round(platform_fee, 4),
        "variable_cost_per_order": round(variable_per_order, 4),
        "unit_contribution": round(contribution_per_order, 4),
        "contribution_margin_ratio": round(contribution_ratio, 4),
        "gross_profit_per_order": round(gross_profit_per_order, 4),
        "monthly_revenue": round(monthly_revenue, 2),
        "monthly_variable_cost": round(monthly_variable, 2),
        "monthly_fixed_cost": round(monthly_fixed, 2),
        "monthly_depreciation": round(monthly_depreciation, 2),
        "monthly_total_cost": round(monthly_total_cost, 2),
        "break_even_daily_orders": round(break_even_daily, 4),
        "break_even_monthly_revenue": round(break_even_revenue, 2),
        "applied_tier_rules": applied_rules,
        "contribution_by_category": contribution_by_category,
    }


def build_break_even_scenarios(analysis_results: Dict[str, Any], points: int = 19) -> List[Dict[str, float]]:
    """Revenue, cost and profit for order volumes from 0.2x to 2.0x the predicted volume."""
    price = float(analysis_results["avg_item_price"])
    variable = float(analysis_results["variable_cost_per_order"])
    fixed = float(analysis_results["monthly_fixed_cost"])
    base = float(analysis_results["predicted_daily_orders"])
    scale = base if base > 0 else 1.0
    multipliers = [0.2 + 1.8 * i / (points - 1) for i in range(points)]

    scenarios: List[Dict[str, float]] = []
    for multiplier in multipliers:
        volume = scale * multiplier if base > 0 else 0.0
        monthly_orders = volume * DAYS_PER_MONTH
        revenue = monthly_orders * price
        cost = fixed + monthly_orders * variable
        scenarios.append(
            {
                "orderVolume": round(volume, 2),
                "totalRevenue": round(revenue, 2),
                "totalCost": round(cost, 2),
                "profit": round(revenue - cost, 2),
            }
        )
    return scenarios


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _shocked_project(project: Project, attribute: str, factor: float) -> Project:
    shocked = project.copy()
    value = float(getattr(shocked, attribute)) * factor
    if attribute in CAPPED_RATE_PARAMETERS:
        value = min(max(value, 0.0), 1.0)
    setattr(shocked, attribute, value)
    return shocked


def _build_suggestions(
    project: Project, results: Dict[str, Any], ranking: Sequence[Tuple[str, float]]
) -> List[str]:
    suggestions: List[str] = []
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", NO_VALUE_SENTINEL))
    margin = float(results.get("gross_profit_margin", 0.0))
    daily = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", NO_VALUE_SENTINEL))
    monthly_orders = daily * DAYS_PER_MONTH

    if net < 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f}). Reduce fixed costs or raise order volume and average item price."
        )
    else:
        suggestions.append(f"Monthly net profit is positive ({net:,.0f}); the store is viable under current assumptions.")

    if project.initial_investment > 0:
        if payback < 0:
            suggestions.append("The initial investment is not recovered under current assumptions.")
        elif payback > BENCHMARKS["payback_period_months"].industry_value:
            suggestions.append(
                f"Payback period ({payback:.1f} months) exceeds the {BENCHMARKS['payback_period_months'].industry_value:.0f}-month benchmark; consider lower initial investment."
            )

    if break_even > 0 and daily < break_even:
        suggestions.append(
            f"Predicted daily orders ({daily:.1f}) are below break-even ({break_even:.1f}); focus on exposure and conversion."
        )

    if margin < BENCHMARKS["gross_profit_margin"].industry_value:
        suggestions.append(
            f"Gross profit margin ({margin:.1%}) is below the {BENCHMARKS['gross_profit_margin'].industry_value:.0%} benchmark; review ingredient and packaging costs."
        )

    ingredient_bench = BENCHMARKS["ingredient_cost_ratio"].industry_value
    if project.ingredient_cost_ratio > ingredient_bench:
        suggestions.append(
            f"Ingredient cost ratio ({project.ingredient_cost_ratio:.1%}) is above the {ingredient_bench:.0%} benchmark; negotiate bulk purchasing."
        )

    if project.commission_rate > BENCHMARKS["commission_rate"].industry_value:
        suggestions.append(
            "Delivery commission rate is above the benchmark; prioritise direct-channel orders."
        )

    upcoming = [r.threshold for r in project.tiered_rules if r.threshold > monthly_orders]
    if not results.get("applied_tier_rules") and upcoming:
        suggestions.append(
            f"No tiered cost discount applies yet; reaching {min(upcoming):,.0f} monthly orders unlocks the next discount tier."
        )

    if ranking:
        top_name, top_impact = ranking[0]
        suggestions.append(
            f"Most sensitive driver: {top_name} (+/-{SENSITIVITY_SHOCK:.0%} change moves net profit by about {top_impact:,.0f}). Manage it closely."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank parameters by their impact on monthly net profit and build suggestions.

    Each parameter is shocked by +/-10%; the impact is half the spread between
    the resulting net profits (in currency units per month).
    """
    ranking: List[Tuple[str, float]] = []
    for attribute in SENSITIVE_PARAMETERS:
        up = _net_profit_for(_shocked_project(project, attribute, 1.0 + SENSITIVITY_SHOCK))
        down = _net_profit_for(_shocked_project(project, attribute, 1.0 - SENSITIVITY_SHOCK))
        impact = abs(up - down) / 2.0
        ranking.append((attribute, round(float(impact), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    return {
        "sensitivity_analysis": ranking,
        "suggestions": _build_suggestions(project, analysis_results, ranking),
    }
