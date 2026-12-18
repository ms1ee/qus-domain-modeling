"""Cost structure, contribution margin, break-even, profitability and sensitivity analysis."""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import Any

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60  # equipment is depreciated straight-line over five years
PERTURBATION_RATE = 0.10
MAX_SUGGESTIONS = 5


@dataclass(frozen=True)
class TieredCostRule:
    """A volume-triggered cost tier.

    For ingredient rules ``discount_rate`` is a relative discount on the ingredient ratio.
    For delivery rules ``discount_rate`` is an absolute reduction of the platform fee rate.
    """

    threshold: float
    discount_rate: float
    description: str


INGREDIENT_TIERED_RULES: tuple[TieredCostRule, ...] = (
    TieredCostRule(600, 0.05, "Bulk ingredient purchasing: 5% ingredient discount at >= 600 orders/day"),
    TieredCostRule(400, 0.03, "Bulk ingredient purchasing: 3% ingredient discount at >= 400 orders/day"),
    TieredCostRule(200, 0.01, "Bulk ingredient purchasing: 1% ingredient discount at >= 200 orders/day"),
)

DELIVERY_TIERED_RULES: tuple[TieredCostRule, ...] = (
    TieredCostRule(400, 0.01, "Delivery subsidy: platform fee reduced by 1 point at >= 400 orders/day"),
)

# (attribute name, display label) for the sensitivity ranking.
SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("avg_item_price", "Average item price"),
    ("daily_customers", "Daily passing customers"),
    ("conversion_rate", "Order conversion base rate"),
    ("subsidy_rate", "Platform subsidy rate"),
    ("category_influence_factor", "Category influence factor"),
    ("ingredient_cost_ratio", "Ingredient cost ratio"),
    ("packaging_cost_ratio", "Packaging cost ratio"),
    ("commission_rate", "Delivery commission rate"),
    ("platform_fee_rate", "Platform fee rate"),
    ("monthly_rent", "Monthly rent"),
    ("monthly_labor_cost", "Monthly core labor cost"),
    ("monthly_marketing_cost", "Monthly marketing cost"),
)


def _apply_tiered_rules(
    base_rate: float,
    daily_orders: float,
    rules: tuple[TieredCostRule, ...],
    relative: bool,
) -> tuple[float, list[str]]:
    for rule in sorted(rules, key=lambda r: r.threshold, reverse=True):
        if daily_orders >= rule.threshold:
            if relative:
                rate = base_rate * (1.0 - rule.discount_rate)
            else:
                rate = max(0.0, base_rate - rule.discount_rate)
            return rate, [rule.description]
    return base_rate, []


def _ratio_pct(part: float, whole: float) -> float:
    if whole > 0:
        return part / whole * 100.0
    return 0.0 if part == 0 else math.inf


def _compare_to_benchmark(actual: float, benchmark: float, higher_is_better: bool) -> dict[str, Any]:
    meets = actual >= benchmark if higher_is_better else actual <= benchmark
    return {
        "actual": float(actual),
        "benchmark": float(benchmark),
        "status": "meets" if meets else "misses",
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly economics for a forecast.

    Returned keys (none is None):
        predicted_daily_orders, avg_item_price (customer unit price after subsidy),
        gross_profit_margin (percent), net_profit (monthly), payback_period_months
        (float('inf') when the store never pays back), plus cost, contribution,
        break-even and benchmark details.
    """
    orders = max(0.0, float(prediction_results["average_daily_orders"]))
    price = max(
        0.0,
        float(
            prediction_results.get(
                "customer_unit_price",
                project.avg_item_price * (1.0 - project.subsidy_rate),
            )
        ),
    )

    daily_revenue = orders * price
    monthly_revenue = daily_revenue * DAYS_PER_MONTH

    ingredient_rate, ingredient_tiers = _apply_tiered_rules(
        project.ingredient_cost_ratio, orders, INGREDIENT_TIERED_RULES, relative=True
    )
    platform_rate, delivery_tiers = _apply_tiered_rules(
        project.platform_fee_rate, orders, DELIVERY_TIERED_RULES, relative=False
    )

    variable_costs = {
        "ingredients": monthly_revenue * ingredient_rate,
        "packaging": monthly_revenue * project.packaging_cost_ratio,
        "commission": monthly_revenue * project.commission_rate,
        "platform_fee": monthly_revenue * platform_rate,
    }
    variable_total = sum(variable_costs.values())

    fixed_costs = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": project.initial_investment / DEPRECIATION_MONTHS,
    }
    fixed_total = sum(fixed_costs.values())

    cost_of_goods = variable_costs["ingredients"] + variable_costs["packaging"]
    gross_profit = monthly_revenue - cost_of_goods
    gross_margin = gross_profit / monthly_revenue * 100.0 if monthly_revenue > 0 else 0.0

    contribution = monthly_revenue - variable_total
    contribution_ratio = contribution / monthly_revenue if monthly_revenue > 0 else 0.0
    unit_contribution = price * contribution_ratio

    net_profit = contribution - fixed_total

    investment = project.initial_investment
    if investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = investment / net_profit
    else:
        payback = math.inf

    if contribution_ratio > 0:
        break_even_revenue = fixed_total / contribution_ratio
        break_even_orders = (
            break_even_revenue / (DAYS_PER_MONTH * price) if price > 0 else math.inf
        )
    else:
        break_even_revenue = math.inf
        break_even_orders = math.inf

    labor_ratio = _ratio_pct(project.monthly_labor_cost, monthly_revenue)
    rent_ratio = _ratio_pct(project.monthly_rent, monthly_revenue)

    benchmark_comparison = {
        "gross_profit_margin": _compare_to_benchmark(
            gross_margin, BENCHMARKS["gross_profit_margin"].value, higher_is_better=True
        ),
        "labor_cost_ratio": _compare_to_benchmark(
            labor_ratio, BENCHMARKS["labor_cost_ratio"].value, higher_is_better=False
        ),
        "rent_cost_ratio": _compare_to_benchmark(
            rent_ratio, BENCHMARKS["rent_cost_ratio"].value, higher_is_better=False
        ),
        "payback_period_months": _compare_to_benchmark(
            payback, BENCHMARKS["payback_period_months"].value, higher_is_better=False
        ),
    }

    return {
        "predicted_daily_orders": float(orders),
        "avg_item_price": float(price),
        "gross_profit_margin": float(gross_margin),
        "net_profit": float(net_profit),
        "payback_period_months": float(payback),
        "daily_revenue": float(daily_revenue),
        "monthly_revenue": float(monthly_revenue),
        "monthly_gross_profit": float(gross_profit),
        "variable_costs": {k: float(v) for k, v in variable_costs.items()},
        "fixed_costs": {k: float(v) for k, v in fixed_costs.items()},
        "monthly_variable_costs": float(variable_total),
        "monthly_fixed_costs": float(fixed_total),
        "contribution_margin_monthly": float(contribution),
        "contribution_margin_ratio": float(contribution_ratio),
        "variable_cost_ratio": float(1.0 - contribution_ratio),
        "unit_contribution": float(unit_contribution),
        "break_even_daily_orders": float(break_even_orders),
        "break_even_monthly_revenue": float(break_even_revenue),
        "labor_cost_ratio": float(labor_ratio),
        "rent_cost_ratio": float(rent_ratio),
        "applied_cost_tiers": ingredient_tiers + delivery_tiers,
        "benchmark_comparison": benchmark_comparison,
        "volume_curves": list(prediction_results.get("volume_curves", [])),
    }


def _evaluate(project: Project) -> dict:
    return analyze_costs_and_profits(project, predict_daily_orders(project))


def _build_suggestions(
    project: Project,
    analysis: dict,
    ranking: list[tuple[str, float]],
) -> list[str]:
    issues: list[tuple[int, str]] = []
    net = analysis["net_profit"]
    orders = analysis["predicted_daily_orders"]
    break_even = analysis["break_even_daily_orders"]

    if net < 0:
        issues.append(
            (
                1,
                f"Monthly net profit is negative ({net:,.0f}). Fixed costs are not covered at the "
                "forecast volume; prioritize traffic and conversion growth or fixed-cost reduction.",
            )
        )
    if math.isfinite(break_even) and orders < break_even:
        issues.append(
            (
                1,
                f"Forecast of {orders:.0f} orders/day is below the break-even volume of "
                f"{break_even:.0f} orders/day; expand exposure or lift in-store conversion.",
            )
        )

    gross_margin = analysis["gross_profit_margin"]
    gross_benchmark = BENCHMARKS["gross_profit_margin"].value
    if gross_margin < gross_benchmark:
        issues.append(
            (
                2,
                f"Gross profit margin {gross_margin:.1f}% is below the {gross_benchmark:.0f}% "
                "benchmark; renegotiate ingredient supply, tighten portion control and cut waste.",
            )
        )

    payback = analysis["payback_period_months"]
    payback_benchmark = BENCHMARKS["payback_period_months"].value
    if payback > payback_benchmark:
        issues.append(
            (
                2,
                "Payback period is "
                + ("not achieved" if not math.isfinite(payback) else f"{payback:.1f} months")
                + f", above the {payback_benchmark:.0f}-month benchmark; review the initial "
                "investment and the profit ramp-up plan.",
            )
        )

    labor_ratio = analysis["labor_cost_ratio"]
    labor_benchmark = BENCHMARKS["labor_cost_ratio"].value
    if labor_ratio > labor_benchmark:
        issues.append(
            (
                3,
                f"Labor cost is {labor_ratio:.1f}% of revenue versus a {labor_benchmark:.0f}% "
                "benchmark; optimize peak-shift scheduling and cross-train staff.",
            )
        )

    rent_ratio = analysis["rent_cost_ratio"]
    rent_benchmark = BENCHMARKS["rent_cost_ratio"].value
    if rent_ratio > rent_benchmark:
        issues.append(
            (
                4,
                f"Rent is {rent_ratio:.1f}% of revenue versus a {rent_benchmark:.0f}% benchmark; "
                "consider lease renegotiation or a lower-cost location.",
            )
        )

    channel_ratio = project.commission_rate + project.platform_fee_rate
    if channel_ratio > 0.25:
        issues.append(
            (
                3,
                f"Delivery channel fees total {channel_ratio:.0%} of revenue; shift part of the "
                "volume to owned channels and negotiate platform terms.",
            )
        )

    if project.subsidy_rate > 0.10:
        issues.append(
            (
                4,
                f"Platform subsidy rate of {project.subsidy_rate:.0%} is above the 10% guideline; "
                "limit subsidized campaigns to peak periods.",
            )
        )

    issues.sort(key=lambda item: item[0])

    lever_count = 3 if net < 0 else 2
    levers = [
        f"Key lever: {label} moves monthly net profit by {score:,.0f} for a "
        f"{PERTURBATION_RATE:.0%} change; review it in every operating meeting."
        for label, score in ranking[:lever_count]
    ]
    issue_slots = max(1, MAX_SUGGESTIONS - len(levers))
    suggestions = [text for _, text in issues[:issue_slots]] + levers
    if not suggestions:
        suggestions = [
            "All monitored metrics meet the benchmarks; keep tracking them monthly against the forecast."
        ]
    return suggestions[:MAX_SUGGESTIONS]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank key factors by their effect on monthly net profit and suggest improvements.

    Each factor is raised by 10% in turn and the absolute change in monthly net profit is
    recorded. Returns:
        {"suggestions": list[str], "sensitivity_analysis": list[(factor name, float)]}
    with the sensitivity list sorted from most to least influential.
    """
    base_net = float(analysis_results["net_profit"])
    ranking: list[tuple[str, float]] = []

    for attribute, label in SENSITIVITY_FACTORS:
        perturbed = copy.deepcopy(project)
        current = float(getattr(perturbed, attribute))
        setattr(perturbed, attribute, current * (1.0 + PERTURBATION_RATE))
        result = _evaluate(perturbed)
        delta = float(result["net_profit"]) - base_net
        ranking.append((label, float(abs(delta))))

    ranking.sort(key=lambda item: item[1], reverse=True)
    suggestions = _build_suggestions(project, analysis_results, ranking)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
