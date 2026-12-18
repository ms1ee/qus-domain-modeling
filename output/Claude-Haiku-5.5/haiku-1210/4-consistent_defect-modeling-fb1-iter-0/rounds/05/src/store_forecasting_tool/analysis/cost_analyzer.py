"""Cost structure, contribution margin, profit, break-even and sensitivity analysis.

Conventions:
    * All monetary results are in the same currency unit as the project inputs.
    * Monthly figures use DAYS_PER_MONTH operating days.
    * Net profit is the monthly net profit (contribution less fixed costs).
    * Equipment depreciation = initial investment / (DEPRECIATION_YEARS x 12).
    * Payback period is in months; 0.0 when no investment is needed, and
      NEVER_PAYS_BACK_MONTHS when the store never pays back (non-positive monthly net profit).
    * Break-even order volume is in average orders per day; math.inf when unreachable.
    * "avg_item_price" is the project's list price; "customer_unit_price" is the price
      after the platform subsidy, which is used for revenue.
"""

from __future__ import annotations

import copy
import math

from ..config import DAYS_PER_MONTH, DEPRECIATION_YEARS, SENSITIVITY_STEP
from ..core.project_models import TieredCostRule
from .prediction_engine import predict_daily_orders

# Sentinel payback period (months) reported when the store never pays back.
NEVER_PAYS_BACK_MONTHS = 999.0

# Tiered cost structures (threshold in average daily orders)
INGREDIENT_BULK_TIERS = (TieredCostRule(300.0, 0.03), TieredCostRule(600.0, 0.06))
DELIVERY_SUBSIDY_TIERS = (TieredCostRule(150.0, 0.10), TieredCostRule(300.0, 0.20))

# Parameters in the order they are entered in the CLI; used for ranking tie-breaks
# and for listing key factors in input order.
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
    "platform_subsidy_rate",
)

PARAMETER_LABELS = {
    "avg_item_price": "Average customer unit price",
    "daily_customers": "Daily passing customers",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly promotional expenses",
    "platform_subsidy_rate": "Platform subsidy rate",
}


def tier_discount(volume: float, tiers) -> float:
    """Discount rate of the highest tier reached by the given volume."""
    discount = 0.0
    for rule in tiers:
        if volume >= rule.threshold:
            discount = max(discount, rule.discount_rate)
    return discount


def analyze_costs_and_profits(project, prediction_results: dict) -> dict:
    """Compute cost structure, contribution, profit KPIs and break-even figures."""
    orders = float(prediction_results["predicted_daily_orders"])
    list_price = float(project.avg_item_price)
    price = float(
        prediction_results.get(
            "subsidized_unit_price",
            list_price * (1.0 - float(project.platform_subsidy_rate)),
        )
    )
    days = DAYS_PER_MONTH

    ingredient_discount = tier_discount(orders, INGREDIENT_BULK_TIERS)
    delivery_discount = tier_discount(orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_unit = list_price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_unit = list_price * project.packaging_cost_ratio
    commission_unit = price * project.commission_rate
    platform_unit = price * project.platform_fee_rate * (1.0 - delivery_discount)
    variable_unit = ingredient_unit + packaging_unit + commission_unit + platform_unit
    contribution_unit = price - variable_unit

    monthly_revenue = orders * price * days
    monthly_variable = variable_unit * orders * days
    monthly_contribution = monthly_revenue - monthly_variable

    depreciation = project.initial_investment / (DEPRECIATION_YEARS * 12)
    fixed_items = [
        ("Rent", "fixed", project.monthly_rent),
        ("Core personnel salaries", "fixed", project.monthly_labor_cost),
        ("Promotional expenses", "fixed", project.monthly_marketing_cost),
        ("Equipment depreciation", "fixed", depreciation),
    ]
    monthly_fixed = sum(amount for _, _, amount in fixed_items)
    monthly_net = monthly_contribution - monthly_fixed

    monthly_gross = monthly_revenue - (ingredient_unit + packaging_unit) * orders * days
    gross_margin = monthly_gross / monthly_revenue if monthly_revenue > 0 else 0.0
    net_margin = monthly_net / monthly_revenue if monthly_revenue > 0 else 0.0
    contribution_ratio = contribution_unit / price if price > 0 else 0.0

    if project.initial_investment <= 0:
        payback = 0.0
    elif monthly_net > 0:
        payback = project.initial_investment / monthly_net
    else:
        payback = NEVER_PAYS_BACK_MONTHS

    if contribution_unit > 0:
        break_even_orders = monthly_fixed / (contribution_unit * days)
    else:
        break_even_orders = math.inf
    break_even_revenue = (
        break_even_orders * price * days if math.isfinite(break_even_orders) else math.inf
    )

    cost_items = [
        {"name": "Ingredients", "behavior": "variable", "monthly_amount": ingredient_unit * orders * days},
        {"name": "Packaging", "behavior": "variable", "monthly_amount": packaging_unit * orders * days},
        {"name": "Commission", "behavior": "variable", "monthly_amount": commission_unit * orders * days},
        {"name": "Platform fee", "behavior": "variable", "monthly_amount": platform_unit * orders * days},
    ]
    cost_items.extend(
        {"name": name, "behavior": behavior, "monthly_amount": amount}
        for name, behavior, amount in fixed_items
    )

    categories = dict(project.categories)
    total_share = sum(v for v in categories.values() if v > 0) or 1.0
    category_contribution = {}
    for category, ratio in categories.items():
        share = ratio / total_share
        category_contribution[category] = {
            "proportion": round(share, 4),
            "unit_contribution": round(contribution_unit, 2),
            "weighted_contribution": round(contribution_unit * share, 2),
        }

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": list_price,
        "customer_unit_price": price,
        "list_price": list_price,
        "gross_profit_margin": gross_margin,
        "net_profit": monthly_net,
        "net_profit_margin": net_margin,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "monthly_gross_profit": monthly_gross,
        "monthly_variable_costs": monthly_variable,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_contribution": monthly_contribution,
        "depreciation_monthly": depreciation,
        "variable_cost_per_order": variable_unit,
        "ingredient_cost_per_order": ingredient_unit,
        "packaging_cost_per_order": packaging_unit,
        "commission_per_order": commission_unit,
        "platform_fee_per_order": platform_unit,
        "contribution_per_order": contribution_unit,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_order_volume": break_even_orders,
        "break_even_revenue": break_even_revenue,
        "days_per_month": days,
        "ingredient_discount_rate": ingredient_discount,
        "delivery_subsidy_rate": delivery_discount,
        "cost_items": cost_items,
        "category_contribution": category_contribution,
        "exposure": prediction_results.get("exposure", 0.0),
        "in_store_conversion_rate": prediction_results.get("in_store_conversion_rate", 0.0),
        "order_conversion_rate": prediction_results.get("order_conversion_rate", 0.0),
        "demand_patterns": prediction_results.get("demand_patterns", []),
        "weekly_curve": prediction_results.get("weekly_curve", []),
    }


def key_factors_in_input_order(ranking, count: int = 4) -> list[tuple[str, float]]:
    """Take the top-ranked factors and list them in the fixed CLI input order."""
    top = list(ranking)[:count]
    ordered = sorted(top, key=lambda item: SENSITIVITY_PARAMETERS.index(item[0]))
    return [(name, value) for name, value in ordered]


def _net_profit_for(project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project, results: dict, ranking: list) -> list[str]:
    candidates: list[tuple[str, str]] = []
    revenue = float(results.get("monthly_revenue", 0.0))
    gross_margin = float(results.get("gross_profit_margin", 0.0))

    if gross_margin < 0.55:
        candidates.append((
            "Cost of goods",
            f"Gross profit margin is {gross_margin:.1%}, below the 55%-75% benchmark range. "
            "Renegotiate ingredient supply contracts, tighten portion control, and aim for the "
            "bulk-purchase discount tier (300+ orders per day).",
        ))

    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        rent_ratio = project.monthly_rent / revenue
    else:
        labor_ratio = math.inf
        rent_ratio = math.inf

    if labor_ratio > 0.30:
        candidates.append((
            "Labor",
            f"Labor cost is {labor_ratio:.1%} of revenue (benchmark 20%-30%). Align shift schedules "
            "with the weekday/weekend/holiday demand curve to reduce idle staffing.",
        ))
    if rent_ratio > 0.15:
        candidates.append((
            "Rent",
            f"Rent is {rent_ratio:.1%} of revenue (benchmark 5%-15%). Negotiate rent steps or a "
            "revenue-linked lease before signing.",
        ))
    if project.conversion_rate < 0.25:
        candidates.append((
            "Conversion",
            f"In-store conversion of {project.conversion_rate:.1%} is below the 25% benchmark. "
            "Improve menu presentation, combo offers, and in-store signage.",
        ))
    channel_cost = project.commission_rate + project.platform_fee_rate
    if channel_cost > 0.20:
        candidates.append((
            "Sales channels",
            f"Platform commission and fees total {channel_cost:.1%} of price. Shift part of the "
            "volume to owned channels such as member ordering and direct delivery.",
        ))

    payback = float(results.get("payback_period_months", NEVER_PAYS_BACK_MONTHS))
    if payback > 36:
        candidates.append((
            "Investment recovery",
            "Payback exceeds 36 months or is not reached. Reduce the initial investment, cut "
            "fixed costs, or raise order volume before committing capital.",
        ))

    if ranking:
        top_name = ranking[0][0]
        top_label = PARAMETER_LABELS.get(top_name, top_name)
        candidates.append((
            "Sensitivity",
            f"The most sensitive profit driver is '{top_label}' (net profit swings by "
            f"{ranking[0][1]:,.2f} for a +/-{SENSITIVITY_STEP:.0%} change). Put the strongest "
            "monitoring and control effort on this input.",
        ))

    fillers: list[tuple[str, str]] = [
        ("Demand planning", "Stage staffing and inventory to the weekday, weekend and holiday "
                            "demand curve produced by the forecast engine."),
        ("Subsidy strategy", "Use platform subsidies selectively in off-peak periods, since "
                             "demand responds to subsidised prices through the price elasticity."),
        ("Forecast tracking", "Compare actual daily orders with the forecast every week and "
                              "recalibrate exposure and conversion inputs monthly."),
        ("Promotion budget", "Tie promotional spending to measurable order uplift and review it "
                             "every month."),
    ]

    combined = candidates + fillers
    return [f"{area}: {text}" for area, text in combined][:5]


def perform_sensitivity_analysis(project, analysis_results: dict) -> dict:
    """Rank input parameters by their impact on monthly net profit and build suggestions.

    The impact of a parameter is the absolute change in monthly net profit when the
    parameter moves by -/+ SENSITIVITY_STEP (relative change).
    """
    impacts: dict[str, float] = {}
    for param in SENSITIVITY_PARAMETERS:
        base_value = float(getattr(project, param))
        if base_value == 0.0:
            impacts[param] = 0.0
            continue
        low_project = copy.copy(project)
        setattr(low_project, param, base_value * (1.0 - SENSITIVITY_STEP))
        high_project = copy.copy(project)
        setattr(high_project, param, base_value * (1.0 + SENSITIVITY_STEP))
        impacts[param] = abs(_net_profit_for(high_project) - _net_profit_for(low_project))

    ranking = sorted(
        impacts.items(),
        key=lambda item: (-item[1], SENSITIVITY_PARAMETERS.index(item[0])),
    )
    sensitivity = [(name, round(value, 2)) for name, value in ranking]

    return {
        "sensitivity_analysis": sensitivity,
        "key_factors": key_factors_in_input_order(sensitivity),
        "suggestions": _build_suggestions(project, analysis_results, sensitivity),
    }
