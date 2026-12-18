"""Cost structure, profit, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from ..core.project_models import Project

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
NOT_PAID_BACK = -1.0
PAYBACK_BENCHMARK_MONTHS = 24.0
GROSS_MARGIN_BENCHMARK = 0.60
LABOR_RATIO_BENCHMARK = 0.25
RENT_RATIO_BENCHMARK = 0.12
CHANNEL_RATIO_BENCHMARK = 0.20
SENSITIVITY_STEP = 0.10
MIN_SUGGESTIONS = 3
MAX_SUGGESTIONS = 5


@dataclass(frozen=True)
class TieredCostRule:
    """A volume- or revenue-tiered discount on a cost item."""

    cost_item: str  # "ingredient" or "platform_fee"
    metric: str  # "monthly_revenue" or "monthly_orders"
    threshold: float
    discount_rate: float
    description: str


TIERED_COST_RULES: tuple[TieredCostRule, ...] = (
    TieredCostRule(
        "ingredient", "monthly_revenue", 300_000.0, 0.05,
        "Bulk purchasing discount on ingredients (monthly revenue >= 300000)",
    ),
    TieredCostRule(
        "platform_fee", "monthly_orders", 3_000.0, 0.20,
        "Delivery subsidy on platform fees (monthly orders >= 3000)",
    ),
)

SENSITIVITY_FACTORS: tuple[tuple[str, str, Optional[str]], ...] = (
    ("Average item price", "price", None),
    ("Daily order volume", "orders", None),
    ("Ingredient cost ratio", "param", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "param", "packaging_cost_ratio"),
    ("Commission rate", "param", "commission_rate"),
    ("Platform fee rate", "param", "platform_fee_rate"),
    ("Monthly rent", "param", "monthly_rent"),
    ("Monthly labor cost", "param", "monthly_labor_cost"),
    ("Monthly marketing cost", "param", "monthly_marketing_cost"),
)


def _cost_parameters(project: Project) -> dict[str, float]:
    return {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
    }


def build_financial_model(
    project: Project,
    daily_orders: float,
    price: Optional[float] = None,
    overrides: Optional[dict[str, float]] = None,
) -> dict[str, Any]:
    """Monthly financial model: costs, profit, contribution and break-even."""
    params = _cost_parameters(project)
    if overrides:
        params.update(overrides)
    unit_price = float(project.avg_item_price if price is None else price)
    daily = max(0.0, float(daily_orders))
    monthly_orders = daily * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * unit_price

    ingredient_rate = params["ingredient_cost_ratio"]
    platform_rate = params["platform_fee_rate"]
    applied: list[str] = []
    for rule in TIERED_COST_RULES:
        metric_value = monthly_revenue if rule.metric == "monthly_revenue" else monthly_orders
        if metric_value < rule.threshold:
            continue
        applied.append(rule.description)
        if rule.cost_item == "ingredient":
            ingredient_rate *= 1.0 - rule.discount_rate
        elif rule.cost_item == "platform_fee":
            platform_rate *= 1.0 - rule.discount_rate

    packaging_rate = params["packaging_cost_ratio"]
    commission_rate = params["commission_rate"]
    variable_ratio = ingredient_rate + packaging_rate + commission_rate + platform_rate

    variable_items = {
        "Ingredients": monthly_revenue * ingredient_rate,
        "Packaging": monthly_revenue * packaging_rate,
        "Delivery commissions": monthly_revenue * commission_rate,
        "Platform fees": monthly_revenue * platform_rate,
    }
    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_items = {
        "Rent": params["monthly_rent"],
        "Core personnel salaries": params["monthly_labor_cost"],
        "Promotional expenses": params["monthly_marketing_cost"],
        "Equipment depreciation": depreciation,
    }
    variable_total = sum(variable_items.values())
    fixed_total = sum(fixed_items.values())
    gross_profit = monthly_revenue - variable_items["Ingredients"] - variable_items["Packaging"]
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - variable_total - fixed_total
    cash_flow = net_profit + depreciation

    contribution_ratio = 1.0 - variable_ratio
    unit_contribution = unit_price * contribution_ratio
    if contribution_ratio > 0 and unit_price > 0:
        break_even_revenue = fixed_total / contribution_ratio
        break_even_daily = break_even_revenue / (DAYS_PER_MONTH * unit_price)
    else:
        break_even_revenue = NOT_PAID_BACK
        break_even_daily = NOT_PAID_BACK

    return {
        "daily_orders": daily,
        "monthly_orders": monthly_orders,
        "unit_price": unit_price,
        "monthly_revenue": monthly_revenue,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "cash_flow_monthly": cash_flow,
        "monthly_variable_costs": variable_total,
        "monthly_fixed_costs": fixed_total,
        "variable_cost_items": variable_items,
        "fixed_cost_items": fixed_items,
        "variable_cost_ratio": variable_ratio,
        "unit_variable_cost": unit_price * variable_ratio,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "break_even_daily_orders": break_even_daily,
        "break_even_monthly_revenue": break_even_revenue,
        "depreciation": depreciation,
        "tiered_discounts_applied": applied,
        "commission_cost": variable_items["Delivery commissions"],
        "platform_fee_cost": variable_items["Platform fees"],
    }


def _payback_months(project: Project, model: dict[str, Any]) -> float:
    investment = project.initial_investment
    if investment <= 0:
        return 0.0
    cash_flow = model["cash_flow_monthly"]
    if cash_flow > 0:
        return investment / cash_flow
    return NOT_PAID_BACK


def _profit_under_shift(
    project: Project,
    base_daily: float,
    base_price: float,
    kind: str,
    key: Optional[str],
    multiplier: float,
) -> float:
    price = base_price
    daily = base_daily
    overrides = None
    if kind == "price":
        price = base_price * multiplier
    elif kind == "orders":
        daily = base_daily * multiplier
    else:
        base_value = _cost_parameters(project)[key]
        overrides = {key: base_value * multiplier}
    model = build_financial_model(project, daily, price=price, overrides=overrides)
    return float(model["net_profit"])


def rank_sensitivity_factors(project: Project, daily_orders: float, price: float) -> list[tuple[str, float]]:
    """Rank factors by the swing in monthly net profit for a +/-10% change."""
    ranking: list[tuple[str, float]] = []
    for label, kind, key in SENSITIVITY_FACTORS:
        up = _profit_under_shift(project, daily_orders, price, kind, key, 1.0 + SENSITIVITY_STEP)
        down = _profit_under_shift(project, daily_orders, price, kind, key, 1.0 - SENSITIVITY_STEP)
        ranking.append((label, round(abs(up - down), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)
    return ranking


def _build_suggestions(
    project: Project,
    analysis_results: dict[str, Any],
    model: dict[str, Any],
    ranking: list[tuple[str, float]],
) -> list[str]:
    prioritized: list[tuple[int, str]] = []
    daily = model["daily_orders"]
    break_even = model["break_even_daily_orders"]

    gross_margin = model["gross_profit_margin"]
    if gross_margin < GROSS_MARGIN_BENCHMARK:
        prioritized.append((
            1,
            f"Gross profit margin is {gross_margin:.1%}, below the {GROSS_MARGIN_BENCHMARK:.0%} benchmark. "
            "Renegotiate ingredient supply contracts, consolidate bulk purchasing and tighten portion control.",
        ))

    if model["net_profit"] <= 0:
        if break_even > 0:
            prioritized.append((
                0,
                f"The store is loss-making at {daily:.1f} orders/day. Raise daily orders above the "
                f"break-even level of {break_even:.1f} or reduce fixed costs.",
            ))
        else:
            prioritized.append((
                0,
                "Contribution margin is non-positive; revise pricing or the variable cost structure.",
            ))

    if break_even > 0 and daily > 0 and daily < break_even * 1.2:
        prioritized.append((
            1,
            f"Margin of safety is below 20% (forecast {daily:.1f} vs break-even {break_even:.1f} orders/day). "
            "Invest in traffic and conversion initiatives to widen the buffer.",
        ))

    revenue = model["monthly_revenue"]
    if revenue > 0:
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > LABOR_RATIO_BENCHMARK:
            prioritized.append((
                2,
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {LABOR_RATIO_BENCHMARK:.0%}). "
                "Optimize shift scheduling and cross-train staff across peak periods.",
            ))
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > RENT_RATIO_BENCHMARK:
            prioritized.append((
                2,
                f"Rent is {rent_ratio:.1%} of revenue (benchmark {RENT_RATIO_BENCHMARK:.0%}). "
                "Negotiate lease terms or prioritize locations with higher traffic per unit of rent.",
            ))
        channel_ratio = (model["commission_cost"] + model["platform_fee_cost"]) / revenue
        if channel_ratio > CHANNEL_RATIO_BENCHMARK:
            prioritized.append((
                2,
                f"Delivery commissions and platform fees take {channel_ratio:.1%} of revenue "
                f"(benchmark {CHANNEL_RATIO_BENCHMARK:.0%}). Grow self-owned channels and membership programs.",
            ))

    payback = analysis_results.get("payback_period_months")
    if payback is None:
        payback = _payback_months(project, model)
    if payback < 0 or payback > PAYBACK_BENCHMARK_MONTHS:
        if payback < 0:
            detail = "the store does not pay back under current assumptions"
        else:
            detail = f"payback of {payback:.1f} months exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month target"
        prioritized.append((
            3,
            f"Investment recovery is weak: {detail}. Consider lowering the initial investment, "
            "for example through equipment leasing or phased fit-out.",
        ))

    prioritized.sort(key=lambda item: item[0])
    texts = [text for _, text in prioritized]
    for label, score in ranking[:MAX_SUGGESTIONS]:
        texts.append(
            f"Key profit driver: {label}. A +/-10% change moves monthly net profit by {score:,.0f}; "
            "treat it as a priority control variable."
        )
    return texts[:MAX_SUGGESTIONS]


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Derive KPIs (orders, unit price, margin, net profit, payback) from the forecast."""
    daily = float(prediction_results["predicted_daily_orders"])
    model = build_financial_model(project, daily, price=project.avg_item_price)
    customer_price = float(prediction_results.get("customer_unit_price", project.avg_item_price))
    payback = _payback_months(project, model)
    return {
        "predicted_daily_orders": round(daily, 2),
        "avg_item_price": round(customer_price, 2),
        "list_item_price": round(project.avg_item_price, 2),
        "gross_profit_margin": round(model["gross_profit_margin"], 4),
        "net_profit": round(model["net_profit"], 2),
        "payback_period_months": round(payback, 2),
        "monthly_revenue": round(model["monthly_revenue"], 2),
        "monthly_fixed_costs": round(model["monthly_fixed_costs"], 2),
        "monthly_variable_costs": round(model["monthly_variable_costs"], 2),
        "cash_flow_monthly": round(model["cash_flow_monthly"], 2),
        "unit_contribution": round(model["unit_contribution"], 4),
        "contribution_margin_ratio": round(model["contribution_margin_ratio"], 4),
        "break_even_daily_orders": round(model["break_even_daily_orders"], 2),
        "break_even_monthly_revenue": round(model["break_even_monthly_revenue"], 2),
        "fixed_cost_items": {k: round(v, 2) for k, v in model["fixed_cost_items"].items()},
        "variable_cost_items": {k: round(v, 2) for k, v in model["variable_cost_items"].items()},
        "tiered_discounts_applied": list(model["tiered_discounts_applied"]),
    }


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Sensitivity ranking and data-driven improvement suggestions."""
    daily = float(analysis_results["predicted_daily_orders"])
    price = project.avg_item_price
    model = build_financial_model(project, daily, price=price)
    ranking = rank_sensitivity_factors(project, daily, price)
    suggestions = _build_suggestions(project, analysis_results, model, ranking)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
