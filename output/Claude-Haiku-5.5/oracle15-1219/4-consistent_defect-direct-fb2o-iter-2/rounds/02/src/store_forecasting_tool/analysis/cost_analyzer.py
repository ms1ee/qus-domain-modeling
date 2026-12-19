"""Cost structure, profitability, break-even, sensitivity and improvement suggestions."""
from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Tuple

from ..core.project_models import DEPRECIATION_MONTHS, SENSITIVITY_FACTORS, Project
from .prediction_engine import category_match_score, predict_daily_orders

DAYS_PER_MONTH = 30
PAYBACK_CAP_MONTHS = 999.0
UNREACHABLE_ORDERS = 999999.0
SENSITIVITY_STEP = 0.10

# Tiered cost structure: (monthly order threshold, ingredient discount), highest tier first.
INGREDIENT_TIERS = ((9000, 0.08), (6000, 0.04))
# Delivery subsidy: platform fee reduction once monthly orders reach the threshold.
DELIVERY_SUBSIDY_ORDERS = 7500
DELIVERY_SUBSIDY_REDUCTION = 0.20

BENCHMARK_GROSS_MARGIN = 0.60
BENCHMARK_RENT_SHARE = 0.15
BENCHMARK_LABOR_SHARE = 0.25
BENCHMARK_PAYBACK_MONTHS = 24.0
BENCHMARK_CHANNEL_SHARE = 0.25


def ingredient_discount(monthly_orders: float) -> float:
    for threshold, discount in INGREDIENT_TIERS:
        if monthly_orders >= threshold:
            return discount
    return 0.0


def cost_structure(project: Project, daily_orders: float, unit_price: float) -> Dict[str, float]:
    """Compute per-order and monthly cost structure (fixed vs variable, tiered discounts)."""
    monthly_orders = daily_orders * DAYS_PER_MONTH
    disc = ingredient_discount(monthly_orders)
    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - disc)
    if monthly_orders >= DELIVERY_SUBSIDY_ORDERS:
        platform_ratio = project.platform_fee_rate * (1.0 - DELIVERY_SUBSIDY_REDUCTION)
    else:
        platform_ratio = project.platform_fee_rate

    ingredient_per = unit_price * ingredient_ratio
    packaging_per = unit_price * project.packaging_cost_ratio
    commission_per = unit_price * project.commission_rate
    platform_per = unit_price * platform_ratio

    variable_per_order = ingredient_per + packaging_per + commission_per + platform_per
    contribution_per_order = unit_price - variable_per_order

    monthly_revenue = unit_price * monthly_orders
    monthly_cogs = (ingredient_per + packaging_per) * monthly_orders
    monthly_variable = variable_per_order * monthly_orders
    monthly_depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + monthly_depreciation
    )
    return {
        "monthly_orders": monthly_orders,
        "ingredient_discount": disc,
        "ingredient_per_order": ingredient_per,
        "packaging_per_order": packaging_per,
        "commission_per_order": commission_per,
        "platform_per_order": platform_per,
        "variable_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "monthly_revenue": monthly_revenue,
        "monthly_cogs": monthly_cogs,
        "monthly_variable_cost": monthly_variable,
        "monthly_depreciation": monthly_depreciation,
        "monthly_fixed_cost": monthly_fixed,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute KPIs: order volume, unit price, gross margin, net profit and payback period."""
    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results.get("effective_price", project.avg_item_price))
    cs = cost_structure(project, orders, price)

    revenue = cs["monthly_revenue"]
    gross_profit = revenue - cs["monthly_cogs"]
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0
    total_cost = cs["monthly_variable_cost"] + cs["monthly_fixed_cost"]
    net_profit = revenue - total_cost

    if net_profit > 0:
        if project.initial_investment > 0:
            payback = min(project.initial_investment / net_profit, PAYBACK_CAP_MONTHS)
        else:
            payback = 0.0
    else:
        payback = PAYBACK_CAP_MONTHS

    contribution = cs["contribution_per_order"]
    if contribution > 0:
        break_even = min(cs["monthly_fixed_cost"] / (contribution * DAYS_PER_MONTH), UNREACHABLE_ORDERS)
    else:
        break_even = UNREACHABLE_ORDERS

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "list_price": project.avg_item_price,
        "monthly_revenue": revenue,
        "monthly_cogs": cs["monthly_cogs"],
        "monthly_gross_profit": gross_profit,
        "monthly_variable_cost": cs["monthly_variable_cost"],
        "monthly_fixed_cost": cs["monthly_fixed_cost"],
        "contribution_per_order": contribution,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even,
    }


def _build_suggestions(project: Project, results: dict) -> List[str]:
    candidates: List[str] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    margin = float(results.get("gross_profit_margin", 0.0))
    net_profit = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", PAYBACK_CAP_MONTHS))
    break_even = float(results.get("break_even_daily_orders", UNREACHABLE_ORDERS))
    orders = float(results.get("predicted_daily_orders", 0.0))

    if revenue > 0:
        if margin < BENCHMARK_GROSS_MARGIN:
            candidates.append(
                f"Gross profit margin is {margin:.1%}, below the {BENCHMARK_GROSS_MARGIN:.0%} benchmark: "
                "tighten portion control and negotiate bulk ingredient purchasing to lower product costs."
            )
        rent_share = project.monthly_rent / revenue
        if rent_share > BENCHMARK_RENT_SHARE:
            candidates.append(
                f"Rent accounts for {rent_share:.1%} of revenue (benchmark {BENCHMARK_RENT_SHARE:.0%}): "
                "renegotiate the lease or evaluate a smaller premises."
            )
        labor_share = project.monthly_labor_cost / revenue
        if labor_share > BENCHMARK_LABOR_SHARE:
            candidates.append(
                f"Labor accounts for {labor_share:.1%} of revenue (benchmark {BENCHMARK_LABOR_SHARE:.0%}): "
                "align staffing with the weekday and weekend demand curves to cut idle hours."
            )

    channel_share = project.commission_rate + project.platform_fee_rate
    if channel_share > BENCHMARK_CHANNEL_SHARE:
        candidates.append(
            f"Delivery channel fees total {channel_share:.1%} of price: promote direct ordering and "
            "membership channels to reduce platform dependence."
        )

    if net_profit <= 0:
        if break_even < UNREACHABLE_ORDERS:
            candidates.append(
                f"The store is loss-making at the forecast volume; lift daily orders above the "
                f"break-even level of {break_even:.1f} orders per day."
            )
        else:
            candidates.append(
                "Contribution per order is non-positive; revisit pricing and variable cost ratios."
            )
    elif payback > BENCHMARK_PAYBACK_MONTHS:
        candidates.append(
            f"Payback period of {payback:.1f} months exceeds the {BENCHMARK_PAYBACK_MONTHS:.0f}-month "
            "benchmark; consider reducing initial investment or raising order volume."
        )

    if category_match_score(project.categories) < 0.8:
        candidates.append(
            "The category mix deviates from the benchmark composition; rebalance the menu toward "
            "main dishes and side dishes to lift in-store conversion."
        )
    if project.subsidy_rate > 0.10:
        candidates.append(
            f"Platform subsidy of {project.subsidy_rate:.1%} is high; test a lower subsidy rate to "
            "protect unit economics."
        )
    if orders > 0 and project.marketing_placeholder_check() if False else False:
        pass

    generic = [
        "Review the weekday, weekend and holiday order curves to plan inventory and staffing around demand peaks.",
        "Track marketing spend against incremental orders and reallocate budget toward the best-performing channels.",
        "Run monthly sensitivity checks on price, traffic and conversion to protect profit margins.",
    ]
    for item in generic:
        if len(candidates) >= 3:
            break
        candidates.append(item)
    return candidates[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Perturb each factor by +10% and rank factors by the absolute change in monthly net profit."""
    base_net = float(analysis_results["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        original = float(getattr(project, factor))
        if original == 0:
            impacts.append((factor, 0.0))
            continue
        changed = original * (1.0 + SENSITIVITY_STEP)
        perturbed = replace(project, **{factor: changed})
        prediction = predict_daily_orders(perturbed)
        result = analyze_costs_and_profits(perturbed, prediction)
        impact = abs(result["net_profit"] - base_net)
        impacts.append((factor, round(impact, 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)
    return {
        "suggestions": _build_suggestions(project, analysis_results),
        "sensitivity_analysis": impacts,
    }
