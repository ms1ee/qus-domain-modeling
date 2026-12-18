"""Cost structure, contribution margin, break-even, payback and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Mapping

from ..core.config import (
    BENCHMARKS,
    DAYS_PER_MONTH,
    DEPRECIATION_MONTHS,
    INGREDIENT_DISCOUNT_TIERS,
    PLATFORM_FEE_SUBSIDY_TIERS,
    SENSITIVITY_SHOCK,
)
from .prediction_engine import clamp  # noqa: F401  (re-exported helper for consistency)

SENSITIVITY_FACTORS = (
    ("Daily order volume", "daily_orders"),
    ("Average item price", "avg_item_price"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _value(project: Any, overrides: Mapping[str, float], key: str) -> float:
    if key in overrides:
        return float(overrides[key])
    return float(getattr(project, key))


def _tier_rate(tiers: tuple[tuple[float, float], ...], metric: float) -> float:
    """Return the discount of the highest tier whose threshold is reached."""
    rate = 0.0
    for threshold, tier_rate in tiers:
        if metric >= threshold:
            rate = tier_rate
    return rate


def compute_monthly_financials(project: Any, daily_orders: float,
                               overrides: Mapping[str, float] | None = None) -> dict:
    """Compute monthly revenue, cost breakdown and profit for a daily order volume.

    Tiered cost structures are applied: bulk ingredient discounts depend on monthly
    revenue and delivery platform fee subsidies depend on monthly orders.
    ``overrides`` allows what-if values for sensitivity analysis.
    """
    overrides = overrides or {}
    price = _value(project, overrides, "avg_item_price")
    daily = max(float(daily_orders), 0.0)
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_discount = _tier_rate(INGREDIENT_DISCOUNT_TIERS, revenue)
    platform_discount = _tier_rate(PLATFORM_FEE_SUBSIDY_TIERS, monthly_orders)

    ingredient_ratio = _value(project, overrides, "ingredient_cost_ratio") * (1.0 - ingredient_discount)
    packaging_ratio = _value(project, overrides, "packaging_cost_ratio")
    commission_rate = _value(project, overrides, "commission_rate")
    platform_ratio = _value(project, overrides, "platform_fee_rate") * (1.0 - platform_discount)

    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_fee_cost = revenue * platform_ratio
    variable_cost = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost
    variable_ratio = ingredient_ratio + packaging_ratio + commission_rate + platform_ratio

    gross_profit = revenue - ingredient_cost - packaging_cost

    rent = _value(project, overrides, "monthly_rent")
    labor = _value(project, overrides, "monthly_labor_cost")
    marketing = _value(project, overrides, "monthly_marketing_cost")
    investment = _value(project, overrides, "initial_investment")
    depreciation = investment / DEPRECIATION_MONTHS
    fixed_cost = rent + labor + marketing + depreciation

    total_cost = variable_cost + fixed_cost
    net_profit = revenue - total_cost

    return {
        "daily_orders": daily,
        "monthly_orders": monthly_orders,
        "revenue": revenue,
        "ingredient_discount_rate": ingredient_discount,
        "platform_fee_discount_rate": platform_discount,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "variable_cost": variable_cost,
        "variable_cost_ratio": variable_ratio,
        "gross_profit": gross_profit,
        "rent": rent,
        "labor": labor,
        "marketing": marketing,
        "depreciation": depreciation,
        "fixed_cost": fixed_cost,
        "total_cost": total_cost,
        "net_profit": net_profit,
    }


def compute_payback_months(investment: float, monthly_cash_profit: float) -> float:
    """Payback period in months. Returns infinity when the store never pays back."""
    if investment <= 0:
        return 0.0
    if monthly_cash_profit <= 0:
        return math.inf
    return investment / monthly_cash_profit


def _break_even_metrics(price: float, fin: dict) -> dict:
    contribution_ratio = 1.0 - fin["variable_cost_ratio"]
    fixed = fin["fixed_cost"]
    if price <= 0 or contribution_ratio <= 0:
        break_even_revenue = math.inf
        break_even_daily = math.inf
    else:
        break_even_revenue = fixed / contribution_ratio
        break_even_daily = break_even_revenue / (price * DAYS_PER_MONTH)
    return {
        "break_even_daily_orders": break_even_daily,
        "break_even_revenue_monthly": break_even_revenue,
        "contribution_ratio": contribution_ratio,
        "contribution_margin_per_order": price * contribution_ratio,
    }


def analyze_costs_and_profits(project, prediction_results) -> dict:
    """Analyze costs, profits, break-even and payback for the predicted order volume."""
    daily = float(prediction_results["predicted_daily_orders"])
    price = float(project.avg_item_price)
    fin = compute_monthly_financials(project, daily)

    revenue = fin["revenue"]
    gross_margin = _safe_div(fin["gross_profit"], revenue)
    net_profit = fin["net_profit"]
    payback = compute_payback_months(project.initial_investment, net_profit + fin["depreciation"])

    break_even = _break_even_metrics(price, fin)
    be_daily = break_even["break_even_daily_orders"]
    if not math.isfinite(be_daily) or daily <= 0:
        safety_margin = -1.0
    else:
        safety_margin = (daily - be_daily) / daily

    contribution_monthly = revenue - fin["variable_cost"]
    category_contribution = {}
    unit_contribution = {}
    for category_name, ratio in project.categories.items():
        category_contribution[category_name] = round(contribution_monthly * ratio, 2)
        unit_contribution[category_name] = round(break_even["contribution_margin_per_order"] * ratio, 4)

    return {
        "predicted_daily_orders": round(daily, 4),
        "avg_item_price": price,
        "customer_unit_price": float(prediction_results.get("customer_unit_price", price)),
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": revenue,
        "monthly_gross_profit": fin["gross_profit"],
        "fixed_costs_monthly": fin["fixed_cost"],
        "variable_costs_monthly": fin["variable_cost"],
        "variable_cost_ratio": fin["variable_cost_ratio"],
        "contribution_margin_per_order": break_even["contribution_margin_per_order"],
        "break_even_daily_orders": be_daily,
        "break_even_revenue_monthly": break_even["break_even_revenue_monthly"],
        "safety_margin": safety_margin,
        "ingredient_discount_rate": fin["ingredient_discount_rate"],
        "platform_fee_discount_rate": fin["platform_fee_discount_rate"],
        "cost_structure": {
            "fixed": {
                "rent": fin["rent"],
                "labor": fin["labor"],
                "marketing": fin["marketing"],
                "depreciation": fin["depreciation"],
            },
            "variable": {
                "ingredient": fin["ingredient_cost"],
                "packaging": fin["packaging_cost"],
                "commission": fin["commission_cost"],
                "platform_fee": fin["platform_fee_cost"],
            },
        },
        "category_contribution": category_contribution,
        "unit_contribution_by_category": unit_contribution,
    }


def _net_profit_with_shock(project, daily: float, key: str, factor: float) -> float:
    if key == "daily_orders":
        return compute_monthly_financials(project, daily * factor)["net_profit"]
    base_value = float(getattr(project, key))
    return compute_monthly_financials(project, daily, {key: base_value * factor})["net_profit"]


def _build_suggestions(project, fin: dict, break_even: dict, daily: float, ranking: list) -> list[str]:
    revenue = fin["revenue"]
    candidates: list[str] = []

    if revenue > 0:
        gross_margin = fin["gross_profit"] / revenue
        if (project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]
                or gross_margin < BENCHMARKS["gross_profit_margin"]):
            candidates.append(
                f"Ingredient cost is {project.ingredient_cost_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['ingredient_cost_ratio']:.0%}) and gross margin is {gross_margin:.1%}: "
                "negotiate bulk purchasing tiers, standardize recipes and cut portioning waste."
            )

        labor_ratio = fin["labor"] / revenue
        if labor_ratio > BENCHMARKS["labor_cost_ratio"]:
            candidates.append(
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['labor_cost_ratio']:.0%}): align shifts with peak hours, cross-train "
                "staff and use self-ordering to raise labor productivity."
            )

        rent_ratio = fin["rent"] / revenue
        if rent_ratio > BENCHMARKS["rent_cost_ratio"]:
            candidates.append(
                f"Rent is {rent_ratio:.1%} of revenue (benchmark {BENCHMARKS['rent_cost_ratio']:.0%}): "
                "renegotiate lease terms, add revenue-share clauses or consider a smaller frontage."
            )

        channel_ratio = (fin["commission_cost"] + fin["platform_fee_cost"]) / revenue
        if channel_ratio > BENCHMARKS["channel_cost_ratio"]:
            candidates.append(
                f"Commission and platform fees take {channel_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['channel_cost_ratio']:.0%}): grow private-domain ordering through a "
                "mini-program and membership, and limit subsidised promotions."
            )

        marketing_ratio = fin["marketing"] / revenue
        if marketing_ratio > BENCHMARKS["marketing_cost_ratio"]:
            candidates.append(
                f"Marketing spend is {marketing_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['marketing_cost_ratio']:.0%}): shift budget toward measurable campaigns "
                "with a clear return."
            )

    cash_profit = fin["net_profit"] + fin["depreciation"]
    payback = compute_payback_months(project.initial_investment, cash_profit)
    if math.isfinite(payback) and payback > BENCHMARKS["payback_months"]:
        candidates.append(
            f"Estimated payback is {payback:.1f} months, above the {BENCHMARKS['payback_months']:.0f}-month "
            "target: reduce the initial investment or raise order volume and average price."
        )

    be_daily = break_even["break_even_daily_orders"]
    if math.isfinite(be_daily) and daily > 0:
        safety = (daily - be_daily) / daily
        if safety < BENCHMARKS["safety_margin"]:
            candidates.append(
                f"Break-even requires {be_daily:.1f} orders/day against a forecast of {daily:.1f} "
                f"(safety margin {safety:.1%}): prioritize traffic acquisition and conversion campaigns."
            )

    if ranking:
        top_name, top_impact = ranking[0]
        candidates.append(
            f"'{top_name}' is the most sensitive profit driver (about {top_impact:,.0f} net profit "
            "change per 10% move): lock in supplier contracts or pricing controls for it and monitor it weekly."
        )

    generic = [
        "Lift average order value through combo sets, add-on upselling and tiered portion pricing.",
        "Rebalance the category mix toward higher-margin categories to raise contribution per order.",
        "Review the platform subsidy rate so it maximizes net profit rather than order volume alone.",
    ]
    suggestions = candidates[:5]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions[:5]


def perform_sensitivity_analysis(project, analysis_results) -> dict:
    """Rank profit drivers by impact and produce 3-5 improvement suggestions.

    Impact is the average absolute change in monthly net profit caused by a
    +/-10% change in each factor.
    """
    daily = float(analysis_results["predicted_daily_orders"])
    fin = compute_monthly_financials(project, daily)

    ranking: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up = _net_profit_with_shock(project, daily, key, 1.0 + SENSITIVITY_SHOCK)
        down = _net_profit_with_shock(project, daily, key, 1.0 - SENSITIVITY_SHOCK)
        impact = abs(up - down) / 2.0
        ranking.append((label, round(impact, 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    price = float(project.avg_item_price)
    break_even = _break_even_metrics(price, fin)
    suggestions = _build_suggestions(project, fin, break_even, daily, ranking)

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
