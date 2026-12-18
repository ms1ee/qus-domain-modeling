"""Cost structure, contribution margin, break-even, sensitivity and suggestions.

Monetary values are monthly unless stated otherwise. Variable costs are
expressed as ratios of revenue; fixed costs are monthly amounts.
"""

from __future__ import annotations

import copy
from typing import Any

from ..core.benchmarks import check_benchmark
from ..core.project_models import TieredCostRule
from .prediction_engine import calculate_customer_unit_price, predict_daily_orders

DAYS_PER_MONTH = 30
MONTHS_PER_YEAR = 12
MAX_PAYBACK_MONTHS = 999.0
MAX_BREAK_EVEN_ORDERS = 99999.0
PAYBACK_TARGET_MONTHS = 24.0
SENSITIVITY_STEP = 0.10
CHART_POINTS = 60
PRICE_SCENARIOS = (("Base price", 1.0), ("Price -10%", 0.9), ("Price +10%", 1.1))

# Volume-based cost structure: ingredient bulk-purchase discounts and delivery subsidies.
TIERED_COST_RULES: tuple[TieredCostRule, ...] = (
    TieredCostRule(threshold_value=300.0, discount_rate=0.03, applies_to="ingredient_cost"),
    TieredCostRule(threshold_value=600.0, discount_rate=0.06, applies_to="ingredient_cost"),
    TieredCostRule(threshold_value=400.0, discount_rate=0.10, applies_to="platform_fee"),
    TieredCostRule(threshold_value=800.0, discount_rate=0.20, applies_to="platform_fee"),
)

SENSITIVITY_FACTORS = (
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
    "platform_subsidy_rate",
    "category_influence_factor",
)

_RULE_LABELS = {
    "ingredient_cost": "ingredient bulk-purchase discount",
    "platform_fee": "delivery platform subsidy",
}


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def get_tier_discount(applies_to: str, daily_orders: float) -> float:
    """Highest discount rate of active tiers for a cost item at the given volume."""
    rates = [
        rule.discount_rate
        for rule in TIERED_COST_RULES
        if rule.applies_to == applies_to and daily_orders >= rule.threshold_value
    ]
    return max(rates) if rates else 0.0


def variable_cost_breakdown_ratios(project: Any, daily_orders: float) -> dict[str, float]:
    """Effective variable cost ratios (share of revenue) after tiered discounts."""
    return {
        "ingredient_cost_ratio": project.ingredient_cost_ratio
        * (1.0 - get_tier_discount("ingredient_cost", daily_orders)),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": project.platform_fee_rate
        * (1.0 - get_tier_discount("platform_fee", daily_orders)),
    }


def variable_cost_ratio(project: Any, daily_orders: float) -> float:
    """Total variable cost ratio of revenue."""
    return sum(variable_cost_breakdown_ratios(project, daily_orders).values())


def monthly_fixed_costs(project: Any) -> dict[str, float]:
    """Fixed monthly costs: rent, core labor, marketing and equipment depreciation."""
    years = float(project.depreciation_years)
    depreciation = (
        float(project.initial_investment) / (years * MONTHS_PER_YEAR) if years > 0 else 0.0
    )
    rent = float(project.monthly_rent)
    labor = float(project.monthly_labor_cost)
    marketing = float(project.monthly_marketing_cost)
    return {
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "total": rent + labor + marketing + depreciation,
    }


def _break_even_daily_orders(fixed_monthly: float, contribution_per_order: float) -> float:
    if fixed_monthly <= 0:
        return 0.0
    if contribution_per_order <= 0:
        return MAX_BREAK_EVEN_ORDERS
    return min(MAX_BREAK_EVEN_ORDERS, fixed_monthly / (DAYS_PER_MONTH * contribution_per_order))


def _payback_months(initial_investment: float, net_profit_monthly: float) -> float:
    if initial_investment <= 0:
        return 0.0
    if net_profit_monthly <= 0:
        return MAX_PAYBACK_MONTHS
    return min(MAX_PAYBACK_MONTHS, initial_investment / net_profit_monthly)


def analyze_costs_and_profits(project: Any, prediction_results: dict) -> dict:
    """Compute cost structure, profitability, break-even and payback for a project."""
    daily_orders = float(prediction_results.get("predicted_daily_orders", 0.0))
    unit_price = float(
        prediction_results.get("customer_unit_price", calculate_customer_unit_price(project))
    )

    ratios = variable_cost_breakdown_ratios(project, daily_orders)
    var_ratio = sum(ratios.values())
    fixed = monthly_fixed_costs(project)

    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price
    variable_amounts = {key: revenue * value for key, value in ratios.items()}
    total_variable = sum(variable_amounts.values())
    fixed_total = fixed["total"]

    gross_profit = (
        revenue
        - variable_amounts["ingredient_cost_ratio"]
        - variable_amounts["packaging_cost_ratio"]
    )
    net_profit = revenue - total_variable - fixed_total
    gross_margin = _safe_div(gross_profit, revenue)

    contribution = unit_price * (1.0 - var_ratio)
    contribution_ratio = _safe_div(contribution, unit_price)
    break_even = _break_even_daily_orders(fixed_total, contribution)
    payback = _payback_months(float(project.initial_investment), net_profit)

    metric_values = {
        "ingredient_cost_ratio": ratios["ingredient_cost_ratio"],
        "packaging_cost_ratio": ratios["packaging_cost_ratio"],
        "commission_rate": ratios["commission_rate"],
        "platform_fee_rate": ratios["platform_fee_rate"],
        "rent_ratio": _safe_div(fixed["rent"], revenue),
        "labor_ratio": _safe_div(fixed["labor"], revenue),
        "marketing_ratio": _safe_div(fixed["marketing"], revenue),
        "gross_profit_margin": gross_margin,
        "conversion_rate": float(project.conversion_rate),
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "customer_unit_price": unit_price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": gross_profit,
        "monthly_variable_costs": total_variable,
        "variable_cost_breakdown": variable_amounts,
        "variable_cost_ratio": var_ratio,
        "monthly_fixed_costs": fixed_total,
        "fixed_cost_breakdown": fixed,
        "daily_profit": net_profit / DAYS_PER_MONTH,
        "unit_contribution": contribution,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even,
        "metric_values": metric_values,
    }


def build_break_even_scenarios(project: Any, analysis_results: dict) -> list[dict]:
    """Break-even profit curves for several price scenarios (used for the chart)."""
    daily = float(analysis_results["predicted_daily_orders"])
    base_price = float(analysis_results["avg_item_price"])
    var_ratio = variable_cost_ratio(project, daily)
    fixed_total = monthly_fixed_costs(project)["total"]

    scenarios: list[dict] = []
    for label, multiplier in PRICE_SCENARIOS:
        price = base_price * multiplier
        contribution = price * (1.0 - var_ratio)
        break_even = _break_even_daily_orders(fixed_total, contribution)
        reachable = break_even < MAX_BREAK_EVEN_ORDERS
        x_max = max(daily * 2.0, break_even * 1.3 if reachable else 0.0, 10.0)
        orders = [x_max * i / (CHART_POINTS - 1) for i in range(CHART_POINTS)]
        profits = [o * DAYS_PER_MONTH * contribution - fixed_total for o in orders]
        scenarios.append(
            {
                "name": label,
                "unit_price": price,
                "unit_contribution": contribution,
                "break_even_daily_orders": break_even,
                "orders": orders,
                "profits": profits,
            }
        )
    return scenarios


def _run_net_profit(project: Any) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def perform_sensitivity_analysis(project: Any, analysis_results: dict) -> dict:
    """Rank factors by the elasticity of monthly net profit to a +/-10% change.

    Returns:
        {"suggestions": list[str], "sensitivity_analysis": list[(factor, score)]}
        with the sensitivity list sorted by score in descending order.
    """
    base_net = analysis_results.get("net_profit")
    if base_net is None:
        base_net = _run_net_profit(project)
    base_net = float(base_net)
    denominator = 2.0 * SENSITIVITY_STEP * max(abs(base_net), 1.0)

    scores: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            scores.append((factor, 0.0))
            continue
        high = copy.deepcopy(project)
        low = copy.deepcopy(project)
        setattr(high, factor, base_value * (1.0 + SENSITIVITY_STEP))
        setattr(low, factor, base_value * (1.0 - SENSITIVITY_STEP))
        net_high = _run_net_profit(high)
        net_low = _run_net_profit(low)
        score = abs(net_high - net_low) / denominator
        scores.append((factor, round(score, 4)))

    ranking = sorted(scores, key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}


def _build_suggestions(project: Any, analysis: dict, ranking: list[tuple[str, float]]) -> list[str]:
    suggestions: list[str] = []
    daily = float(analysis.get("predicted_daily_orders", 0.0))
    net = float(analysis.get("net_profit", 0.0))
    payback = float(analysis.get("payback_period_months", MAX_PAYBACK_MONTHS))
    break_even = float(analysis.get("break_even_daily_orders", 0.0))
    revenue = float(analysis.get("monthly_revenue", 0.0))

    if revenue <= 0:
        suggestions.append(
            "No revenue is forecast. Check the customer traffic, location and conversion inputs."
        )
        return suggestions

    if net <= 0:
        suggestions.append(
            f"Monthly net profit is negative ({net:,.0f}). Reduce fixed costs or raise daily orders "
            f"to at least {break_even:,.0f} orders per day to break even."
        )
    elif payback >= MAX_PAYBACK_MONTHS:
        suggestions.append("The initial investment does not pay back under current assumptions.")
    elif payback > PAYBACK_TARGET_MONTHS:
        suggestions.append(
            f"Payback period of {payback:.1f} months exceeds the {PAYBACK_TARGET_MONTHS:.0f}-month "
            "target. Consider lowering the investment or improving margins."
        )

    if break_even > 0 and daily < break_even:
        suggestions.append(
            f"Predicted orders ({daily:,.0f}/day) are below the break-even point ({break_even:,.0f}/day)."
        )

    for rule in sorted(TIERED_COST_RULES, key=lambda r: r.threshold_value):
        if daily < rule.threshold_value:
            suggestions.append(
                f"Reaching {rule.threshold_value:,.0f} orders per day unlocks the "
                f"{_RULE_LABELS.get(rule.applies_to, rule.applies_to)} of {rule.discount_rate:.0%}."
            )
            break

    metric_values = analysis.get("metric_values", {})
    for metric, value in metric_values.items():
        if metric == "conversion_rate":
            continue
        if metric == "gross_profit_margin" or revenue > 0:
            message = check_benchmark(metric, float(value))
            if message:
                suggestions.append(message)

    if ranking:
        top = [name for name, score in ranking[:3] if score > 0]
        if top:
            suggestions.append(
                "Net profit is most sensitive to: " + ", ".join(top)
                + ". Prioritize monitoring and negotiating these inputs."
            )
    return suggestions
