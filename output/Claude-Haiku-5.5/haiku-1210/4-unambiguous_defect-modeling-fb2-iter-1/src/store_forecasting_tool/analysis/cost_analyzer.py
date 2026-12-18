"""Cost structure, contribution margin, break-even, profit and sensitivity analysis."""

from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core.project_models import Project
from ..core.validation import benchmark_value
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PERTURBATION = 0.10
INFINITY = float("inf")


@dataclass(frozen=True)
class TieredCostRule:
    """A cost rule that applies once a volume threshold is reached."""

    threshold_value: float
    discount_rate: float
    description: str


# Ingredient discounts apply on monthly order volume (bulk purchasing).
INGREDIENT_TIERED_RULES: Tuple[TieredCostRule, ...] = (
    TieredCostRule(6000.0, 0.05, "Bulk ingredient purchasing at >= 6,000 orders/month: 5% ingredient discount"),
    TieredCostRule(9000.0, 0.08, "Bulk ingredient purchasing at >= 9,000 orders/month: 8% ingredient discount"),
)

# Delivery subsidies reduce the platform fee once daily order volume reaches a threshold.
DELIVERY_TIERED_RULES: Tuple[TieredCostRule, ...] = (
    TieredCostRule(200.0, 0.02, "Delivery subsidy at >= 200 orders/day: 2 percentage-point platform fee reduction"),
)

SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily customer exposure"),
    ("conversion_rate", "In-store conversion rate"),
    ("platform_subsidy_rate", "Platform subsidy rate"),
    ("category_influence_factor", "Category influence factor"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
    ("initial_investment", "Initial investment"),
)


def _applicable_rule(rules: Sequence[TieredCostRule], value: float) -> Optional[TieredCostRule]:
    chosen: Optional[TieredCostRule] = None
    for rule in rules:
        if value >= rule.threshold_value:
            chosen = rule
    return chosen


def _per_order_costs(
    price: float, project: Project, ingredient_discount: float, delivery_subsidy: float
) -> Dict[str, float]:
    return {
        "ingredient": price * project.ingredient_cost_ratio * (1.0 - ingredient_discount),
        "packaging": price * project.packaging_cost_ratio,
        "commission": price * project.commission_rate,
        "platform_fee": price * max(0.0, project.platform_fee_rate - delivery_subsidy),
    }


def _fixed_costs(project: Project) -> Dict[str, float]:
    return {
        "rent": project.monthly_rent,
        "labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }


def _break_even_daily_orders(fixed_monthly: float, contribution_per_order: float) -> float:
    if contribution_per_order <= 0:
        return INFINITY
    return fixed_monthly / (contribution_per_order * DAYS_PER_MONTH)


def _break_even_scenarios(
    project: Project, ingredient_discount: float, delivery_subsidy: float
) -> List[Dict[str, Any]]:
    definitions: List[Tuple[str, Dict[str, float]]] = [
        ("Base case", {}),
        ("No platform subsidy", {"platform_subsidy_rate": 0.0}),
        ("Average item price +10%", {"avg_item_price": project.avg_item_price * 1.10}),
        ("Monthly rent -10%", {"monthly_rent": project.monthly_rent * 0.90}),
        ("Ingredient cost ratio -5%", {"ingredient_cost_ratio": project.ingredient_cost_ratio * 0.95}),
        ("Platform fee rate -2 pts", {"platform_fee_rate": max(0.0, project.platform_fee_rate - 0.02)}),
    ]
    scenarios: List[Dict[str, Any]] = []
    for name, changes in definitions:
        scenario = deepcopy(project)
        for attribute, value in changes.items():
            setattr(scenario, attribute, value)
        price = scenario.avg_item_price * (1.0 - scenario.platform_subsidy_rate)
        per_order = _per_order_costs(price, scenario, ingredient_discount, delivery_subsidy)
        contribution = price - sum(per_order.values())
        fixed_monthly = sum(_fixed_costs(scenario).values())
        scenarios.append(
            {
                "scenario_name": name,
                "break_even_daily_orders": _break_even_daily_orders(fixed_monthly, contribution),
                "unit_price": price,
                "contribution_per_order": contribution,
            }
        )
    return scenarios


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute cost structure, margins, profit, payback and break-even figures.

    The customer unit price is ``avg_item_price * (1 - platform_subsidy_rate)``;
    the store funds the subsidy, so revenue per order equals that unit price.
    Payback uses cash profit (net profit plus depreciation). Non-payback is
    reported as infinity rather than None.
    """
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["customer_unit_price"])
    monthly_orders = orders * DAYS_PER_MONTH

    ingredient_rule = _applicable_rule(INGREDIENT_TIERED_RULES, monthly_orders)
    delivery_rule = _applicable_rule(DELIVERY_TIERED_RULES, orders)
    ingredient_discount = ingredient_rule.discount_rate if ingredient_rule else 0.0
    delivery_subsidy = delivery_rule.discount_rate if delivery_rule else 0.0

    per_order = _per_order_costs(price, project, ingredient_discount, delivery_subsidy)
    variable_per_order = sum(per_order.values())
    contribution_per_order = price - variable_per_order
    contribution_margin_ratio = contribution_per_order / price if price > 0 else 0.0

    fixed = _fixed_costs(project)
    fixed_monthly = sum(fixed.values())

    monthly_revenue = price * monthly_orders
    cogs_monthly = (per_order["ingredient"] + per_order["packaging"]) * monthly_orders
    monthly_gross_profit = monthly_revenue - cogs_monthly
    gross_profit_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0

    net_profit = contribution_per_order * monthly_orders - fixed_monthly
    cash_profit = net_profit + fixed["depreciation"]
    investment = project.initial_investment
    if investment <= 0:
        payback_months = 0.0
    elif cash_profit <= 0:
        payback_months = INFINITY
    else:
        payback_months = investment / cash_profit

    break_even = _break_even_daily_orders(fixed_monthly, contribution_per_order)

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "gross_profit_margin": float(gross_profit_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback_months),
        "monthly_orders": float(monthly_orders),
        "monthly_revenue": float(monthly_revenue),
        "monthly_gross_profit": float(monthly_gross_profit),
        "fixed_costs_monthly": float(fixed_monthly),
        "fixed_costs": {key: float(value) for key, value in fixed.items()},
        "variable_costs_per_order": {key: float(value) for key, value in per_order.items()},
        "variable_cost_per_order": float(variable_per_order),
        "contribution_per_order": float(contribution_per_order),
        "contribution_margin_ratio": float(contribution_margin_ratio),
        "break_even_daily_orders": float(break_even),
        "break_even_scenarios": _break_even_scenarios(project, ingredient_discount, delivery_subsidy),
        "ingredient_discount": float(ingredient_discount),
        "delivery_subsidy": float(delivery_subsidy),
        "applied_cost_rules": [
            rule.description for rule in (ingredient_rule, delivery_rule) if rule is not None
        ],
        "is_profitable": bool(net_profit > 0),
    }


def _net_profit_for(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _rank_sensitivity(project: Project) -> List[Tuple[str, float]]:
    """Rank factors by the swing in monthly net profit for a +/-10% change."""
    ranking: List[Tuple[str, float]] = []
    for attribute, label in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        if base_value == 0:
            swing = 0.0
        else:
            low_project = deepcopy(project)
            setattr(low_project, attribute, base_value * (1.0 - PERTURBATION))
            high_project = deepcopy(project)
            setattr(high_project, attribute, base_value * (1.0 + PERTURBATION))
            swing = abs(_net_profit_for(high_project) - _net_profit_for(low_project))
        ranking.append((label, float(swing)))
    ranking.sort(key=lambda item: item[1], reverse=True)
    return ranking


def _build_suggestions(
    project: Project, results: Dict[str, Any], ranking: List[Tuple[str, float]]
) -> List[str]:
    """Pick a data-driven number of improvement areas (2 to 5) by severity."""
    candidates: List[Tuple[float, str]] = []
    revenue = float(results["monthly_revenue"])

    gross_benchmark = benchmark_value("gross_profit_margin")
    gross_margin = float(results["gross_profit_margin"])
    if gross_margin < gross_benchmark:
        candidates.append(
            (
                (gross_benchmark - gross_margin) / gross_benchmark,
                f"Lift gross profit margin from {gross_margin:.1%} toward the {gross_benchmark:.0%} benchmark: "
                "renegotiate ingredient supply contracts, tighten portion control and re-price low-margin items.",
            )
        )

    ingredient_benchmark = benchmark_value("ingredient_cost_ratio")
    if project.ingredient_cost_ratio > ingredient_benchmark:
        candidates.append(
            (
                (project.ingredient_cost_ratio - ingredient_benchmark) / ingredient_benchmark,
                f"Ingredient cost ratio is {project.ingredient_cost_ratio:.1%} against a "
                f"{ingredient_benchmark:.0%} benchmark: review recipes and use bulk purchasing tiers.",
            )
        )

    if revenue > 0:
        rent_benchmark = benchmark_value("rent_to_revenue_ratio")
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > rent_benchmark:
            candidates.append(
                (
                    (rent_ratio - rent_benchmark) / rent_benchmark,
                    f"Rent takes {rent_ratio:.1%} of revenue (benchmark {rent_benchmark:.0%}): "
                    "negotiate lease terms or improve sales density to dilute occupancy cost.",
                )
            )
        labor_benchmark = benchmark_value("labor_to_revenue_ratio")
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > labor_benchmark:
            candidates.append(
                (
                    (labor_ratio - labor_benchmark) / labor_benchmark,
                    f"Core labor takes {labor_ratio:.1%} of revenue (benchmark {labor_benchmark:.0%}): "
                    "optimise shift scheduling and cross-train staff.",
                )
            )

    conversion_benchmark = benchmark_value("conversion_rate")
    if project.conversion_rate < conversion_benchmark:
        candidates.append(
            (
                (conversion_benchmark - project.conversion_rate) / conversion_benchmark,
                f"In-store conversion of {project.conversion_rate:.1%} is below the {conversion_benchmark:.0%} "
                "benchmark: improve storefront visibility, menu layout and promotion.",
            )
        )

    payback = float(results["payback_period_months"])
    payback_target = benchmark_value("payback_period_months")
    if not math.isfinite(payback):
        candidates.append((1.0, "The investment does not pay back under current assumptions: revise pricing or cost structure."))
    elif payback > payback_target:
        candidates.append(
            (
                (payback - payback_target) / payback_target,
                f"Payback of {payback:.1f} months exceeds the {payback_target:.0f}-month target: "
                "reduce initial investment or raise contribution per order.",
            )
        )

    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    if not math.isfinite(break_even):
        candidates.append((1.0, "Contribution per order is not positive: review item pricing and variable costs."))
    elif orders < break_even:
        candidates.append(
            (
                (break_even - orders) / break_even,
                f"Forecast volume of {orders:.1f} orders/day is below the break-even volume of "
                f"{break_even:.1f}: focus on traffic and conversion growth.",
            )
        )

    candidates.sort(key=lambda item: item[0], reverse=True)
    target_count = min(5, max(2, len(candidates)))
    suggestions = [text for _, text in candidates[:target_count]]

    for label, swing in ranking:
        if len(suggestions) >= target_count:
            break
        suggestions.append(
            f"Monitor {label.lower()}: a 10% change moves monthly net profit by about {swing:,.0f}; "
            "set tight controls and review it weekly."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank profit sensitivity factors and generate improvement suggestions.

    Returns a dictionary with:
      - "sensitivity_analysis": list of (factor name, monthly net profit swing) tuples, descending
      - "suggestions": list of improvement suggestion strings
    """
    ranking = _rank_sensitivity(project)
    suggestions = _build_suggestions(project, analysis_results, ranking)
    return {"suggestions": suggestions, "sensitivity_analysis": ranking}
