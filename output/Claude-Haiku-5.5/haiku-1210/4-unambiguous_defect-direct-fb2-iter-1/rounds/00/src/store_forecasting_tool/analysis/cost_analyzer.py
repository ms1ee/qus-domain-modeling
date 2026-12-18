"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project
from ..core.validators import (
    BENCHMARK_GROSS_MARGIN_MIN,
    BENCHMARK_INGREDIENT_RATIO_MAX,
    BENCHMARK_LABOR_RATIO_MAX,
    BENCHMARK_PAYBACK_MAX_MONTHS,
    BENCHMARK_PACKAGING_RATIO_MAX,
    BENCHMARK_PLATFORM_RATIO_MAX,
    BENCHMARK_RENT_RATIO_MAX,
)
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 999999.0
MAX_SUGGESTIONS = 5

# Tiered cost structure: (minimum daily orders, multiplier on ingredient ratio), highest tier first.
INGREDIENT_DISCOUNT_TIERS: tuple[tuple[float, float], ...] = (
    (400.0, 0.92),
    (300.0, 0.94),
    (200.0, 0.97),
)
# Tiered platform delivery subsidy: (minimum daily orders, share of monthly revenue), highest tier first.
DELIVERY_REBATE_TIERS: tuple[tuple[float, float], ...] = (
    (400.0, 0.02),
    (250.0, 0.01),
)

# Factors for sensitivity analysis: (label, parameter key in build_params output).
SENSITIVITY_FACTORS: tuple[tuple[str, str], ...] = (
    ("Average item price", "unit_price"),
    ("Daily order volume", "daily_orders"),
    ("Ingredient cost ratio", "ingredient_cost_ratio"),
    ("Packaging cost ratio", "packaging_cost_ratio"),
    ("Monthly rent", "monthly_rent"),
    ("Monthly labor cost", "monthly_labor_cost"),
    ("Monthly marketing cost", "monthly_marketing_cost"),
    ("Commission rate", "commission_rate"),
    ("Platform fee rate", "platform_fee_rate"),
)
SENSITIVITY_STEP = 0.10


def ingredient_discount(daily_orders: float) -> float:
    for threshold, multiplier in INGREDIENT_DISCOUNT_TIERS:
        if daily_orders >= threshold:
            return multiplier
    return 1.0


def delivery_rebate_rate(daily_orders: float) -> float:
    for threshold, rate in DELIVERY_REBATE_TIERS:
        if daily_orders >= threshold:
            return rate
    return 0.0


def build_params(project: Project, daily_orders: float, unit_price: float) -> dict[str, float]:
    """Assemble the cost parameter set used by ``compute_financials``."""
    return {
        "daily_orders": float(daily_orders),
        "unit_price": float(unit_price),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def compute_financials(params: dict[str, float]) -> dict[str, Any]:
    """Monthly financials: fixed vs variable costs, gross margin, net profit."""
    orders = max(0.0, float(params["daily_orders"]))
    price = max(0.0, float(params["unit_price"]))

    monthly_orders = orders * DAYS_PER_MONTH
    revenue = monthly_orders * price

    ingredient_ratio = float(params["ingredient_cost_ratio"]) * ingredient_discount(orders)
    packaging_ratio = float(params["packaging_cost_ratio"])
    commission_rate = float(params["commission_rate"])
    platform_rate = float(params["platform_fee_rate"])

    ingredient_cost = revenue * ingredient_ratio
    packaging_cost = revenue * packaging_ratio
    commission_cost = revenue * commission_rate
    platform_cost = revenue * platform_rate

    gross_profit = revenue - ingredient_cost - packaging_cost
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    fixed_breakdown = {
        "rent": float(params["monthly_rent"]),
        "labor": float(params["monthly_labor_cost"]),
        "marketing": float(params["monthly_marketing_cost"]),
        "depreciation": float(params["initial_investment"]) / DEPRECIATION_MONTHS,
    }
    fixed_costs = sum(fixed_breakdown.values())
    variable_breakdown = {
        "ingredients": ingredient_cost,
        "packaging": packaging_cost,
        "commission": commission_cost,
        "platform_fee": platform_cost,
    }
    variable_costs = sum(variable_breakdown.values())

    rebate = revenue * delivery_rebate_rate(orders)
    net_profit = revenue - variable_costs - fixed_costs + rebate

    variable_ratio = ingredient_ratio + packaging_ratio + commission_rate + platform_rate
    contribution = price * (1.0 - variable_ratio)

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_ratio_effective": ingredient_ratio,
        "fixed_cost_breakdown": fixed_breakdown,
        "fixed_costs": fixed_costs,
        "variable_cost_breakdown": variable_breakdown,
        "variable_costs": variable_costs,
        "variable_cost_ratio": variable_ratio,
        "contribution_per_order": contribution,
        "rebate_monthly": rebate,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
    }


def _break_even(fin: dict[str, Any]) -> tuple[float, bool]:
    fixed = fin["fixed_costs"]
    contribution = fin["contribution_per_order"]
    if fixed <= 0:
        return 0.0, True
    if contribution <= 0:
        return BREAK_EVEN_CAP_ORDERS, False
    breakeven = fixed / (DAYS_PER_MONTH * contribution)
    if breakeven >= BREAK_EVEN_CAP_ORDERS:
        return BREAK_EVEN_CAP_ORDERS, False
    return float(breakeven), True


def _payback(investment: float, net_profit: float) -> tuple[float, bool]:
    if investment <= 0:
        return 0.0, True
    if net_profit <= 0:
        return PAYBACK_CAP_MONTHS, False
    months = investment / net_profit
    if months > PAYBACK_CAP_MONTHS:
        return PAYBACK_CAP_MONTHS, False
    return float(months), True


def analyze_costs_and_profits(project: Project, prediction_results: dict | None = None) -> dict:
    """Analyse costs and profits for the predicted order volume.

    No returned value is None. When the store never pays back, the payback
    period is capped at 999 months and ``payback_within_horizon`` is False.
    """
    if prediction_results is None:
        prediction_results = predict_daily_orders(project)

    orders = float(prediction_results["predicted_daily_orders"])
    price = float(prediction_results["effective_unit_price"])
    fin = compute_financials(build_params(project, orders, price))

    payback, payback_ok = _payback(float(project.initial_investment), fin["net_profit"])
    breakeven, breakeven_ok = _break_even(fin)
    safety = max(0.0, (orders - breakeven) / orders) if (breakeven_ok and orders > 0) else 0.0
    revenue = fin["monthly_revenue"]
    net_margin = fin["net_profit"] / revenue if revenue > 0 else 0.0

    return {
        "predicted_daily_orders": orders,
        "avg_item_price": price,
        "list_price": float(project.avg_item_price),
        "monthly_revenue": float(revenue),
        "monthly_gross_profit": float(fin["gross_profit"]),
        "gross_profit_margin": float(fin["gross_profit_margin"]),
        "fixed_costs_monthly": float(fin["fixed_costs"]),
        "fixed_cost_breakdown": {k: float(v) for k, v in fin["fixed_cost_breakdown"].items()},
        "variable_costs_monthly": float(fin["variable_costs"]),
        "variable_cost_breakdown": {k: float(v) for k, v in fin["variable_cost_breakdown"].items()},
        "variable_cost_ratio": float(fin["variable_cost_ratio"]),
        "contribution_per_order": float(fin["contribution_per_order"]),
        "rebate_monthly": float(fin["rebate_monthly"]),
        "net_profit": float(fin["net_profit"]),
        "annual_net_profit": float(fin["net_profit"] * 12),
        "net_margin": float(net_margin),
        "payback_period_months": float(payback),
        "payback_within_horizon": bool(payback_ok),
        "break_even_daily_orders": float(breakeven),
        "break_even_feasible": bool(breakeven_ok),
        "margin_of_safety": float(safety),
        "prediction": dict(prediction_results),
    }


def _elasticity(base_value: float, up_value: float, down_value: float) -> float:
    if base_value == 0:
        return 0.0
    return (up_value - down_value) / base_value / (2 * SENSITIVITY_STEP)


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their effect on monthly net profit and generate suggestions.

    ``sensitivity_analysis`` is a list of (factor name, elasticity) pairs, where
    elasticity is the % change in net profit per 1% change in the factor,
    sorted by absolute impact (largest first).
    """
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    base = build_params(project, orders, price)
    base_fin = compute_financials(base)
    base_net = base_fin["net_profit"]

    sensitivity: list[tuple[str, float]] = []
    for label, key in SENSITIVITY_FACTORS:
        up = dict(base)
        down = dict(base)
        up[key] = base[key] * (1 + SENSITIVITY_STEP)
        down[key] = base[key] * (1 - SENSITIVITY_STEP)
        net_up = compute_financials(up)["net_profit"]
        net_down = compute_financials(down)["net_profit"]
        sensitivity.append((label, round(_elasticity(base_net, net_up, net_down), 4)))
    sensitivity.sort(key=lambda item: abs(item[1]), reverse=True)

    suggestions = _build_suggestions(project, analysis_results, base_fin, sensitivity)
    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}


def _build_suggestions(
    project: Project,
    analysis_results: dict,
    fin: dict[str, Any],
    sensitivity: list[tuple[str, float]],
) -> list[str]:
    found: list[str] = []
    revenue = fin["monthly_revenue"]

    if revenue > 0:
        margin = fin["gross_profit_margin"]
        if margin < BENCHMARK_GROSS_MARGIN_MIN:
            found.append(
                f"Gross profit margin is {margin:.1%}, below the {BENCHMARK_GROSS_MARGIN_MIN:.0%} "
                "benchmark: renegotiate ingredient supply, tighten portioning or revise menu prices."
            )
        ingredient = fin["ingredient_ratio_effective"]
        if ingredient > BENCHMARK_INGREDIENT_RATIO_MAX:
            found.append(
                f"Effective ingredient cost is {ingredient:.1%} of revenue (benchmark "
                f"{BENCHMARK_INGREDIENT_RATIO_MAX:.0%}): consolidate purchasing to reach volume discount tiers."
            )
        packaging = project.packaging_cost_ratio
        if packaging > BENCHMARK_PACKAGING_RATIO_MAX:
            found.append(
                f"Packaging cost is {packaging:.1%} of revenue (benchmark "
                f"{BENCHMARK_PACKAGING_RATIO_MAX:.0%}): switch to standardised, lower-cost packaging."
            )
        rent_ratio = fin["fixed_cost_breakdown"]["rent"] / revenue
        if rent_ratio > BENCHMARK_RENT_RATIO_MAX:
            found.append(
                f"Rent takes {rent_ratio:.1%} of revenue (benchmark {BENCHMARK_RENT_RATIO_MAX:.0%}): "
                "review lease terms or prioritise higher-traffic sites."
            )
        labor_ratio = fin["fixed_cost_breakdown"]["labor"] / revenue
        if labor_ratio > BENCHMARK_LABOR_RATIO_MAX:
            found.append(
                f"Labor cost is {labor_ratio:.1%} of revenue (benchmark {BENCHMARK_LABOR_RATIO_MAX:.0%}): "
                "optimise shift scheduling and core staffing levels."
            )
        platform_ratio = project.commission_rate + project.platform_fee_rate
        if platform_ratio > BENCHMARK_PLATFORM_RATIO_MAX:
            found.append(
                f"Commission and platform fees total {platform_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARK_PLATFORM_RATIO_MAX:.0%}): push direct-ordering channels."
            )

    if fin["net_profit"] < 0:
        found.append(
            "The store is loss-making at the predicted order volume: raise volume, cut fixed costs or adjust pricing."
        )

    payback = float(analysis_results.get("payback_period_months", PAYBACK_CAP_MONTHS))
    payback_ok = bool(analysis_results.get("payback_within_horizon", payback < PAYBACK_CAP_MONTHS))
    if not payback_ok or payback > BENCHMARK_PAYBACK_MAX_MONTHS:
        found.append(
            f"Payback period is {payback:.1f} months"
            + ("" if payback_ok else " (not reached within the model horizon)")
            + f"; the target is {BENCHMARK_PAYBACK_MAX_MONTHS:.0f} months or less."
        )

    breakeven_ok = bool(analysis_results.get("break_even_feasible", True))
    safety = float(analysis_results.get("margin_of_safety", 0.0))
    if breakeven_ok and fin["net_profit"] >= 0 and safety < 0.2:
        found.append(
            f"Margin of safety above break-even is only {safety:.1%}: "
            "build order volume buffers through promotions or off-peak campaigns."
        )

    if sensitivity:
        top_label, top_value = sensitivity[0]
        direction = "increases" if top_value > 0 else "decreases"
        found.append(
            f"Net profit is most sensitive to {top_label.lower()} (a 1% change moves profit by "
            f"{abs(top_value):.2f}%, and a rise {direction} profit): prioritise managing this factor."
        )

    if not found:
        return ["All key metrics are within benchmarks; maintain current operations and monitor monthly."]
    return found[:MAX_SUGGESTIONS]
