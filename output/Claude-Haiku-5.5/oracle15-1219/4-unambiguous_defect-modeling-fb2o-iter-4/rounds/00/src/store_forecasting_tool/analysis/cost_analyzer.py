"""Cost structure, contribution margin, break-even, sensitivity and improvement analysis.

Monetary values are monthly unless stated otherwise. Revenue per order is the
customer unit price (list price after the platform subsidy discount, which the
store bears). Depreciation is the initial investment spread over
DEPRECIATION_MONTHS. A store that never pays back reports payback_period_months
as float('inf').
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass

from ..config import DAYS_PER_MONTH, DEPRECIATION_MONTHS, INDUSTRY_BENCHMARKS
from ..core.validation import NUMERIC_RANGES
from .prediction_engine import predict_daily_orders

INFINITE = float("inf")
SENSITIVITY_STEP = 0.10
MIN_MARGIN_OF_SAFETY = 0.20
MAX_SUGGESTIONS = 5

VOLUME_DRIVEN_FACTORS = (
    "daily_customers",
    "conversion_rate",
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
COST_DRIVEN_FACTORS = (
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
)

COST_BEHAVIOR = {
    "ingredient": "variable",
    "packaging": "variable",
    "commission": "variable",
    "platform_fee": "variable",
    "rent": "fixed",
    "labor": "fixed",
    "marketing": "fixed",
    "depreciation": "fixed",
}

# Relative price index for category keywords (used for category unit contribution)
CATEGORY_PRICE_INDEX = {
    "drink": 0.5,
    "beverage": 0.5,
    "dessert": 0.6,
    "snack": 0.6,
    "side": 0.7,
    "set": 1.3,
    "combo": 1.4,
    "main": 1.1,
    "meal": 1.1,
}


@dataclass(frozen=True)
class TieredCostRule:
    """A tiered cost structure rule.

    cost_item: "ingredient" (discount rate applied to ingredient cost) or
               "platform_fee" (discount rate subtracted from the platform fee rate).
    metric:    "monthly_revenue" or "daily_orders" - the value compared to threshold.
    """

    cost_item: str
    metric: str
    threshold: float
    discount_rate: float
    description: str


TIERED_COST_RULES = (
    TieredCostRule("ingredient", "monthly_revenue", 100000.0, 0.03,
                   "Bulk purchasing: 3% ingredient discount at monthly revenue >= 100,000"),
    TieredCostRule("ingredient", "monthly_revenue", 200000.0, 0.06,
                   "Bulk purchasing: 6% ingredient discount at monthly revenue >= 200,000"),
    TieredCostRule("platform_fee", "daily_orders", 150.0, 0.02,
                   "Delivery subsidy: platform fee rate reduced by 2 points at >= 150 orders/day"),
)


def _applied_rules(daily_orders: float, monthly_revenue: float) -> list[TieredCostRule]:
    best: dict[str, TieredCostRule] = {}
    for rule in TIERED_COST_RULES:
        value = monthly_revenue if rule.metric == "monthly_revenue" else daily_orders
        if value >= rule.threshold:
            current = best.get(rule.cost_item)
            if current is None or rule.threshold > current.threshold:
                best[rule.cost_item] = rule
    return list(best.values())


def _monthly_financials(project, daily_orders: float) -> dict:
    """Core monthly P&L for a given average daily order volume."""
    daily_orders = max(float(daily_orders), 0.0)
    unit_price = project.avg_item_price * (1.0 - project.platform_subsidy_rate)
    monthly_orders = daily_orders * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    applied = _applied_rules(daily_orders, revenue)
    ingredient_discount = max(
        [rule.discount_rate for rule in applied if rule.cost_item == "ingredient"], default=0.0
    )
    platform_reduction = max(
        [rule.discount_rate for rule in applied if rule.cost_item == "platform_fee"], default=0.0
    )

    ingredient_rate = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_rate = project.packaging_cost_ratio
    commission_rate = project.commission_rate
    platform_rate = max(0.0, project.platform_fee_rate - platform_reduction)
    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate

    ingredient_cost = revenue * ingredient_rate
    packaging_cost = revenue * packaging_rate
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_rate
    variable_costs = ingredient_cost + packaging_cost + commission_cost + platform_cost

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    rent = project.monthly_rent
    labor = project.monthly_labor_cost
    marketing = project.monthly_marketing_cost
    fixed_costs = rent + labor + marketing + depreciation

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    net_profit = revenue - variable_costs - fixed_costs
    contribution_per_order = unit_price * (1.0 - variable_rate)

    cost_breakdown = {
        "ingredient": ingredient_cost,
        "packaging": packaging_cost,
        "commission": commission_cost,
        "platform_fee": platform_cost,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
    }
    return {
        "unit_price": unit_price,
        "daily_orders": daily_orders,
        "monthly_revenue": revenue,
        "variable_rate": variable_rate,
        "contribution_per_order": contribution_per_order,
        "variable_costs": variable_costs,
        "fixed_costs": fixed_costs,
        "gross_profit": gross_profit,
        "gross_margin": gross_margin,
        "net_profit": net_profit,
        "cost_breakdown": cost_breakdown,
        "applied_rules": applied,
    }


def _break_even_daily(fixed_monthly: float, contribution_per_order: float) -> float:
    if contribution_per_order <= 0:
        return INFINITE
    return fixed_monthly / contribution_per_order / DAYS_PER_MONTH


def _payback_months(investment: float, net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if net_profit <= 0:
        return INFINITE
    return investment / net_profit


def _category_price_index(name: str) -> float:
    lowered = name.lower()
    for keyword, index in CATEGORY_PRICE_INDEX.items():
        if keyword in lowered:
            return index
    return 1.0


def _category_contributions(project, unit_price: float, variable_rate: float) -> dict[str, float]:
    result: dict[str, float] = {}
    for name in project.categories:
        category_price = unit_price * _category_price_index(name)
        result[name] = round(category_price * (1.0 - variable_rate), 4)
    return result


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Cost structure, contribution margin, KPIs and break-even analysis."""
    daily_orders = float(prediction_results["average_daily_orders"])
    fin = _monthly_financials(project, daily_orders)

    break_even = _break_even_daily(fin["fixed_costs"], fin["contribution_per_order"])
    if daily_orders > 0 and math.isfinite(break_even):
        margin_of_safety = (daily_orders - break_even) / daily_orders
    else:
        margin_of_safety = 0.0
    payback = _payback_months(project.initial_investment, fin["net_profit"])

    reference = break_even if math.isfinite(break_even) else daily_orders
    max_daily = max(daily_orders * 2.0, reference * 1.5, 10.0)
    steps = 20
    scenarios = []
    for step in range(steps + 1):
        orders = max_daily * step / steps
        profit = orders * DAYS_PER_MONTH * fin["contribution_per_order"] - fin["fixed_costs"]
        scenarios.append({"daily_orders": orders, "monthly_profit": profit})

    cost_behavior = dict(COST_BEHAVIOR)
    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": project.avg_item_price,
        "customer_unit_price": fin["unit_price"],
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_variable_costs": fin["variable_costs"],
        "monthly_fixed_costs": fin["fixed_costs"],
        "gross_profit_margin": fin["gross_margin"],
        "net_profit": fin["net_profit"],
        "payback_period_months": payback,
        "contribution_per_order": fin["contribution_per_order"],
        "variable_cost_rate": fin["variable_rate"],
        "break_even_daily_orders": break_even,
        "margin_of_safety": margin_of_safety,
        "category_contributions": _category_contributions(project, fin["unit_price"], fin["variable_rate"]),
        "cost_breakdown": fin["cost_breakdown"],
        "cost_behavior": cost_behavior,
        "applied_tiered_rules": [rule.description for rule in fin["applied_rules"]],
        "break_even_scenarios": scenarios,
    }


def _profit_with_scaled_factor(project, field: str, scale: float, base_daily: float) -> float:
    variant = copy.deepcopy(project)
    low, high = NUMERIC_RANGES[field]
    scaled = min(max(getattr(variant, field) * scale, low), high)
    setattr(variant, field, scaled)
    if field in VOLUME_DRIVEN_FACTORS:
        daily = predict_daily_orders(variant)["average_daily_orders"]
    else:
        daily = base_daily
    return _monthly_financials(variant, daily)["net_profit"]


def _build_suggestions(analysis_results: dict, ranked: list[tuple[str, float]]) -> list[str]:
    issues: list[tuple[float, str]] = []
    revenue = float(analysis_results["monthly_revenue"])
    breakdown = analysis_results["cost_breakdown"]

    def share(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    ratio_rules = [
        (
            share(breakdown["ingredient"]),
            INDUSTRY_BENCHMARKS["ingredient_cost_ratio"][1],
            "Ingredient cost",
            "renegotiate supplier contracts, standardize portions and cut waste",
        ),
        (
            share(breakdown["labor"]),
            INDUSTRY_BENCHMARKS["labor_cost_ratio"][1],
            "Labor cost",
            "align shifts with peak hours and cross-train staff",
        ),
        (
            share(breakdown["rent"]),
            INDUSTRY_BENCHMARKS["rent_ratio"][1],
            "Rent",
            "renegotiate the lease or test a higher-traffic location",
        ),
        (
            share(breakdown["marketing"]),
            INDUSTRY_BENCHMARKS["marketing_ratio"][1],
            "Marketing spend",
            "focus promotions on high-conversion channels and repeat customers",
        ),
        (
            share(breakdown["commission"] + breakdown["platform_fee"]),
            INDUSTRY_BENCHMARKS["commission_rate"][1] + INDUSTRY_BENCHMARKS["platform_fee_rate"][1],
            "Platform commission and fees",
            "shift orders to direct channels and negotiate platform rates",
        ),
    ]
    for value, benchmark, label, action in ratio_rules:
        if value > benchmark:
            issues.append(
                (value - benchmark,
                 f"{label} is {value:.1%} of revenue, above the {benchmark:.0%} benchmark; {action}.")
            )

    gross_margin = float(analysis_results["gross_profit_margin"])
    gm_low = INDUSTRY_BENCHMARKS["gross_profit_margin"][0]
    if gross_margin < gm_low:
        issues.append(
            (gm_low - gross_margin,
             f"Gross profit margin is {gross_margin:.1%}, below the {gm_low:.0%} benchmark; "
             "review pricing, portioning and discount policy.")
        )

    net_profit = float(analysis_results["net_profit"])
    if net_profit < 0:
        issues.append(
            (1.0,
             f"The store is loss-making at the forecast volume ({net_profit:,.0f} per month); "
             "raise volume or cut fixed costs.")
        )

    payback = float(analysis_results["payback_period_months"])
    max_payback = INDUSTRY_BENCHMARKS["payback_period_months"][1]
    if not math.isfinite(payback):
        issues.append((0.5, "The initial investment is not recovered at current profit; "
                            "restructure costs or pricing before committing capital."))
    elif payback > max_payback:
        issues.append(
            ((payback - max_payback) / max_payback,
             f"Payback period of {payback:.1f} months exceeds the {max_payback:.0f}-month target; "
             "reduce initial investment or improve monthly profit.")
        )

    break_even = float(analysis_results["break_even_daily_orders"])
    margin = float(analysis_results["margin_of_safety"])
    if not math.isfinite(break_even):
        issues.append((1.0, "Contribution per order is non-positive, so break-even is unreachable; "
                            "revisit pricing and variable cost ratios."))
    elif margin < MIN_MARGIN_OF_SAFETY:
        issues.append(
            (MIN_MARGIN_OF_SAFETY - margin,
             f"Forecast volume is only {margin:.1%} above break-even ({break_even:.1f} orders/day); "
             "increase traffic, conversion or average price.")
        )

    issues.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions.append(
            "All key metrics are within industry benchmarks; keep monitoring conversion and cost ratios monthly."
        )
    if ranked and len(suggestions) < MAX_SUGGESTIONS:
        top_name, top_impact = ranked[0]
        suggestions.append(
            f"Profit is most sensitive to '{top_name}' (swing of {abs(top_impact):.1f}% for a 10% change); "
            "prioritize managing it."
        )
    return suggestions


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Rank factors by profit sensitivity (+/-10%) and derive improvement suggestions."""
    base_daily = float(analysis_results["predicted_daily_orders"])
    base_profit = _monthly_financials(project, base_daily)["net_profit"]

    ranked: list[tuple[str, float]] = []
    for field in VOLUME_DRIVEN_FACTORS + COST_DRIVEN_FACTORS:
        low_profit = _profit_with_scaled_factor(project, field, 1.0 - SENSITIVITY_STEP, base_daily)
        high_profit = _profit_with_scaled_factor(project, field, 1.0 + SENSITIVITY_STEP, base_daily)
        swing_pct = (high_profit - low_profit) / max(abs(base_profit), 1.0) * 100.0
        ranked.append((field, round(swing_pct, 2)))
    ranked.sort(key=lambda item: abs(item[1]), reverse=True)

    return {
        "suggestions": _build_suggestions(analysis_results, ranked),
        "sensitivity_analysis": ranked,
    }
