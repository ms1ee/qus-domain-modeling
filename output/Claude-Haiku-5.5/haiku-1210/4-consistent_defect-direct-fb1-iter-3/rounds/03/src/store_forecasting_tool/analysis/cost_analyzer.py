"""Cost structure, profitability, payback, break-even and sensitivity analysis."""

from __future__ import annotations

from typing import Any

from ..core.project_models import (
    BREAK_EVEN_UNREACHED,
    DAYS_PER_MONTH,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    DEPRECIATION_MONTHS,
    PAYBACK_NOT_REACHED,
    Project,
)

PERTURBATION = 0.10
PAYBACK_TARGET_MONTHS = 24.0
GROSS_MARGIN_TARGET = 0.62
LABOR_RATIO_LIMIT = 0.25
RENT_RATIO_LIMIT = 0.15
PLATFORM_SHARE_LIMIT = 0.25
CONVERSION_TARGET = 0.20
BREAK_EVEN_CURVE_STEPS = 20

SENSITIVITY_FACTORS = (
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


def ingredient_tier_multiplier(daily_orders: float) -> float:
    """Bulk purchasing tiers: higher daily volume unlocks ingredient discounts."""
    if daily_orders >= 300:
        return 0.90
    if daily_orders >= 150:
        return 0.95
    return 1.0


def delivery_commission_offset(daily_orders: float) -> float:
    """Delivery subsidy tier: strong daily volume earns a lower commission rate."""
    return 0.01 if daily_orders >= 200 else 0.0


def _build_params(
    project: Project, daily_orders: float, subsidy_rate: float, price_elasticity: float
) -> dict[str, float]:
    return {
        "avg_item_price": float(project.avg_item_price),
        "daily_orders": max(float(daily_orders), 0.0),
        "platform_subsidy_rate": min(max(float(subsidy_rate), 0.0), 0.5),
        "price_elasticity": float(price_elasticity),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": float(project.platform_fee_rate),
        "monthly_rent": float(project.monthly_rent),
        "monthly_labor_cost": float(project.monthly_labor_cost),
        "monthly_marketing_cost": float(project.monthly_marketing_cost),
        "initial_investment": float(project.initial_investment),
    }


def _evaluate(p: dict[str, float]) -> dict[str, Any]:
    """Evaluate monthly economics for one parameter set."""
    orders = max(float(p["daily_orders"]), 0.0)
    price = p["avg_item_price"] * (1.0 - p["platform_subsidy_rate"])

    tier = ingredient_tier_multiplier(orders)
    commission_effective = max(0.0, p["commission_rate"] - delivery_commission_offset(orders))

    ingredient_per = price * p["ingredient_cost_ratio"] * tier
    packaging_per = price * p["packaging_cost_ratio"]
    commission_per = price * commission_effective
    platform_per = price * p["platform_fee_rate"]
    variable_per = ingredient_per + packaging_per + commission_per + platform_per

    contribution_per = price - variable_per
    gross_profit_per = price - ingredient_per - packaging_per
    gross_margin = gross_profit_per / price if price > 0 else 0.0

    investment = max(p["initial_investment"], 0.0)
    depreciation = investment / DEPRECIATION_MONTHS
    fixed_costs = {
        "rent": p["monthly_rent"],
        "labor": p["monthly_labor_cost"],
        "marketing": p["monthly_marketing_cost"],
        "depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_costs.values())

    monthly_orders = orders * DAYS_PER_MONTH
    monthly_revenue = price * monthly_orders
    monthly_variable = variable_per * monthly_orders
    monthly_contribution = contribution_per * monthly_orders
    net_profit = monthly_contribution - monthly_fixed
    cash_flow = net_profit + depreciation

    if investment <= 0:
        payback = 0.0
    elif cash_flow > 0:
        payback = min(investment / cash_flow, PAYBACK_NOT_REACHED)
    else:
        payback = PAYBACK_NOT_REACHED

    if contribution_per > 0:
        break_even_orders = monthly_fixed / (contribution_per * DAYS_PER_MONTH)
    else:
        break_even_orders = BREAK_EVEN_UNREACHED
    break_even_revenue = break_even_orders * DAYS_PER_MONTH * price

    return {
        "daily_orders": orders,
        "customer_unit_price": price,
        "tier_multiplier": tier,
        "commission_rate_effective": commission_effective,
        "variable_cost_per_order": {
            "ingredient": ingredient_per,
            "packaging": packaging_per,
            "commission": commission_per,
            "platform_fee": platform_per,
        },
        "contribution_per_order": contribution_per,
        "gross_profit_per_order": gross_profit_per,
        "gross_profit_margin": gross_margin,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_variable_cost": monthly_variable,
        "fixed_costs": fixed_costs,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_contribution": monthly_contribution,
        "net_profit": net_profit,
        "cash_flow_monthly": cash_flow,
        "payback_period_months": payback,
        "break_even_daily_orders": break_even_orders,
        "break_even_monthly_revenue": break_even_revenue,
    }


def _break_even_curve(params: dict[str, float], evaluation: dict[str, Any]) -> list[tuple]:
    """Scenario curve: (daily_orders, monthly_revenue, monthly_total_cost, monthly_net_profit)."""
    breakeven = evaluation["break_even_daily_orders"]
    candidates = [100.0, params["daily_orders"] * 2.0]
    if breakeven < BREAK_EVEN_UNREACHED:
        candidates.append(breakeven * 1.5)
    max_orders = max(candidates)
    curve = []
    for step in range(BREAK_EVEN_CURVE_STEPS + 1):
        orders = max_orders * step / BREAK_EVEN_CURVE_STEPS
        ev = _evaluate({**params, "daily_orders": orders})
        total_cost = ev["monthly_variable_cost"] + ev["monthly_fixed_cost"]
        curve.append(
            (
                round(orders, 2),
                round(ev["monthly_revenue"], 2),
                round(total_cost, 2),
                round(ev["net_profit"], 2),
            )
        )
    return curve


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze cost structure, profitability, payback and break-even."""
    orders = max(float(prediction_results.get("predicted_daily_orders", 0.0)), 0.0)
    subsidy = float(
        prediction_results.get(
            "subsidy_rate", getattr(project, "platform_subsidy_rate", DEFAULT_SUBSIDY_RATE)
        )
    )
    elasticity = float(
        prediction_results.get(
            "price_elasticity", getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY)
        )
    )
    params = _build_params(project, orders, subsidy, elasticity)
    evaluation = _evaluate(params)
    curve = _break_even_curve(params, evaluation)

    price = evaluation["customer_unit_price"]
    total_shares = sum(float(v) for v in project.categories.values())
    category_contribution = {}
    for category, ratio in project.categories.items():
        share = ratio / total_shares if total_shares > 0 else 0.0
        category_contribution[category] = round(evaluation["contribution_per_order"] * share, 2)

    margin_of_safety = 0.0
    if orders > 0 and evaluation["break_even_daily_orders"] < BREAK_EVEN_UNREACHED:
        margin_of_safety = (orders - evaluation["break_even_daily_orders"]) / orders

    result = dict(evaluation)
    result.update(
        {
            "predicted_daily_orders": orders,
            # KPI: average unit price actually charged to customers (after platform subsidy).
            "avg_item_price": price,
            "menu_item_price": float(project.avg_item_price),
            "customer_unit_price": price,
            "net_profit": evaluation["net_profit"],
            "payback_period_months": evaluation["payback_period_months"],
            "gross_profit_margin": evaluation["gross_profit_margin"],
            "subsidy_rate": subsidy,
            "price_elasticity": elasticity,
            "contribution_per_order": evaluation["contribution_per_order"],
            "fixed_costs": dict(evaluation["fixed_costs"]),
            "variable_cost_per_order": dict(evaluation["variable_cost_per_order"]),
            "category_unit_contribution": category_contribution,
            "margin_of_safety": round(margin_of_safety, 4),
            "break_even_curve": curve,
        }
    )
    return result


def _apply_factor(base: dict[str, float], factor: str) -> dict[str, float]:
    """Return a scenario in which one factor is increased by PERTURBATION."""
    scenario = dict(base)
    if factor in ("daily_customers", "conversion_rate"):
        scenario["daily_orders"] = base["daily_orders"] * (1.0 + PERTURBATION)
    elif factor == "platform_subsidy_rate":
        old = base["platform_subsidy_rate"]
        new = old + PERTURBATION * max(old, 0.05)
        elasticity = base["price_elasticity"]
        scenario["platform_subsidy_rate"] = new
        scenario["daily_orders"] = base["daily_orders"] * (1.0 + elasticity * new) / (
            1.0 + elasticity * old
        )
    else:
        scenario[factor] = base[factor] * (1.0 + PERTURBATION)
    return scenario


def _build_suggestions(project: Project, evaluation: dict[str, Any]) -> list[str]:
    specific: list[str] = []
    orders = evaluation["daily_orders"]
    breakeven = evaluation["break_even_daily_orders"]
    price = evaluation["customer_unit_price"]
    revenue = evaluation["monthly_revenue"]

    if breakeven >= BREAK_EVEN_UNREACHED or orders < breakeven:
        specific.append(
            f"Daily orders ({orders:.1f}) are below the break-even level "
            f"({breakeven:.1f}); prioritise exposure campaigns and in-store conversion."
        )
    if evaluation["gross_profit_margin"] < GROSS_MARGIN_TARGET:
        specific.append(
            f"Gross margin is {evaluation['gross_profit_margin']:.1%}, below the "
            f"{GROSS_MARGIN_TARGET:.0%} target; negotiate bulk ingredient contracts and "
            "tighten portion control."
        )
    if revenue > 0:
        labor_ratio = evaluation["fixed_costs"]["labor"] / revenue
        rent_ratio = evaluation["fixed_costs"]["rent"] / revenue
        if labor_ratio > LABOR_RATIO_LIMIT:
            specific.append(
                f"Labor cost is {labor_ratio:.1%} of revenue; optimise shift scheduling "
                "against the hourly order curve."
            )
        if rent_ratio > RENT_RATIO_LIMIT:
            specific.append(
                f"Rent is {rent_ratio:.1%} of revenue; renegotiate the lease or seek a "
                "location with higher traffic."
            )
    if price > 0:
        platform_share = (
            evaluation["variable_cost_per_order"]["commission"]
            + evaluation["variable_cost_per_order"]["platform_fee"]
        ) / price
        if platform_share > PLATFORM_SHARE_LIMIT:
            specific.append(
                f"Platform commissions and fees take {platform_share:.1%} of each order; "
                "shift demand toward direct channels and renegotiate platform terms."
            )
    if evaluation["payback_period_months"] >= PAYBACK_TARGET_MONTHS:
        specific.append(
            f"Payback is {evaluation['payback_period_months']:.1f} months, above the "
            f"{PAYBACK_TARGET_MONTHS:.0f}-month target; reduce initial investment or "
            "raise daily volume."
        )
    if project.conversion_rate < CONVERSION_TARGET:
        specific.append(
            f"In-store conversion of {project.conversion_rate:.1%} is low; refine the menu "
            "and category mix to better match local demand."
        )

    generic = [
        "Track weekday, weekend and holiday order curves to schedule staffing and "
        "inventory ahead of demand peaks.",
        "Review promotional spend against incremental orders every month and cut "
        "low-return campaigns.",
        "Shift the category mix toward higher-contribution items and monitor category "
        "contribution monthly.",
        "Keep daily volume above the bulk purchasing tiers to unlock ingredient discounts.",
    ]
    suggestions = specific[:5]
    for item in generic:
        if len(suggestions) >= 3:
            break
        suggestions.append(item)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by impact on monthly net profit and generate improvement suggestions."""
    orders = max(float(analysis_results.get("predicted_daily_orders", 0.0)), 0.0)
    subsidy = float(
        analysis_results.get(
            "subsidy_rate", getattr(project, "platform_subsidy_rate", DEFAULT_SUBSIDY_RATE)
        )
    )
    elasticity = float(
        analysis_results.get(
            "price_elasticity", getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY)
        )
    )
    base = _build_params(project, orders, subsidy, elasticity)
    base_eval = _evaluate(base)
    base_net = base_eval["net_profit"]

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        scenario = _apply_factor(base, factor)
        scenario_net = _evaluate(scenario)["net_profit"]
        impacts.append((factor, round(abs(scenario_net - base_net), 2)))
    impacts.sort(key=lambda item: item[1], reverse=True)

    return {
        "sensitivity_analysis": impacts,
        "suggestions": _build_suggestions(project, base_eval),
    }
