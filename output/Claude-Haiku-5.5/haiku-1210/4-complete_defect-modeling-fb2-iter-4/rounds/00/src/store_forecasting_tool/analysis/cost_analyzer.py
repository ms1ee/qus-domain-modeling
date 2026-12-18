"""Cost structure analysis, contribution margin, break-even and sensitivity analysis."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.project_models import Project
from ..core.validation import BENCHMARKS
from .prediction_engine import (
    DAYS_PER_MONTH,
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    predict_with_parameters,
)

INF = math.inf
DEPRECIATION_MONTHS: int = 36

# Tiered ingredient cost structure: (minimum daily orders, bulk purchase discount).
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = ((600.0, 0.06), (300.0, 0.03))
# Delivery subsidy tier: platform fee rebate once daily orders reach the threshold.
PLATFORM_REBATE_THRESHOLD: float = 400.0
PLATFORM_REBATE_RATE: float = 0.20

CATEGORY_INTENSITY: Dict[str, float] = {
    "drink": 0.6,
    "beverage": 0.6,
    "dessert": 0.8,
    "snack": 0.9,
    "staple": 1.1,
    "main": 1.1,
    "meal": 1.1,
}

SENSITIVITY_FACTORS: Tuple[str, ...] = (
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
    "initial_investment",
)
PARAMETER_FACTORS: Tuple[str, ...] = (
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
_PARAMETER_DEFAULTS: Dict[str, float] = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE,
}
SENSITIVITY_STEP: float = 0.10


def ingredient_bulk_discount(daily_orders: float) -> float:
    """Bulk purchasing discount on ingredient costs for the given daily order volume."""
    for threshold, rate in INGREDIENT_BULK_TIERS:
        if daily_orders >= threshold:
            return rate
    return 0.0


def platform_fee_rebate(daily_orders: float) -> float:
    """Delivery subsidy rebate on the platform fee for the given daily order volume."""
    return PLATFORM_REBATE_RATE if daily_orders >= PLATFORM_REBATE_THRESHOLD else 0.0


def _category_intensity(name: str) -> float:
    lowered = name.lower()
    for keyword, intensity in CATEGORY_INTENSITY.items():
        if keyword in lowered:
            return intensity
    return 1.0


def _run_model(project: Project, params: Dict[str, float]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    prediction = predict_with_parameters(project, **params)
    analysis = analyze_costs_and_profits(project, prediction)
    return prediction, analysis


def _net_profit_with(project: Project, params: Dict[str, float]) -> float:
    return float(_run_model(project, params)[1]["net_profit"])


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Compute monthly cost structure, profit, payback and break-even results."""
    daily_orders = float(prediction_results["average_daily_orders"])
    price = float(prediction_results["effective_unit_price"])
    params = dict(prediction_results.get("forecast_parameters", {}))

    ingredient_discount = ingredient_bulk_discount(daily_orders)
    rebate = platform_fee_rebate(daily_orders)

    # Variable costs per order (proportional to price).
    ingredient_per_order = price * project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_per_order = price * project.packaging_cost_ratio
    commission_per_order = price * project.commission_rate
    platform_per_order = price * project.platform_fee_rate * (1.0 - rebate)
    cogs_per_order = ingredient_per_order + packaging_per_order
    variable_per_order = cogs_per_order + commission_per_order + platform_per_order
    unit_contribution = price - variable_per_order

    # Fixed monthly costs: rent, core labor, promotion and equipment depreciation.
    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    monthly_fixed = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
        + depreciation
    )

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price
    monthly_variable = monthly_orders * variable_per_order
    gross_profit = monthly_revenue - monthly_orders * cogs_per_order
    gross_margin = gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    net_profit = monthly_revenue - monthly_variable - monthly_fixed

    if float(project.initial_investment) <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = float(project.initial_investment) / net_profit
    else:
        payback = INF

    contribution_ratio = unit_contribution / price if price > 0 else 0.0
    if unit_contribution > 0:
        break_even_orders = monthly_fixed / (unit_contribution * DAYS_PER_MONTH)
    else:
        break_even_orders = INF
    if contribution_ratio > 0:
        break_even_revenue = monthly_fixed / contribution_ratio
    else:
        break_even_revenue = INF

    category_contributions: List[Dict[str, Any]] = []
    for name, share in project.normalized_categories().items():
        intensity = _category_intensity(name)
        category_variable = price * (
            project.ingredient_cost_ratio * (1.0 - ingredient_discount) * intensity
            + project.packaging_cost_ratio
            + project.commission_rate
            + project.platform_fee_rate * (1.0 - rebate)
        )
        category_contribution = price - category_variable
        category_contributions.append({
            "category": name,
            "share": share,
            "intensity": intensity,
            "unit_contribution": category_contribution,
            "contribution_margin": category_contribution / price if price > 0 else 0.0,
        })

    upper = max(daily_orders * 2.0, 100.0)
    if math.isfinite(break_even_orders):
        upper = max(upper, break_even_orders * 1.5)
    steps = 10
    profit_scenarios = []
    for step in range(steps + 1):
        orders = upper * step / steps
        scenario_profit = orders * DAYS_PER_MONTH * unit_contribution - monthly_fixed
        profit_scenarios.append({
            "daily_orders": round(orders, 2),
            "monthly_net_profit": round(scenario_profit, 2),
        })

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_revenue": monthly_revenue,
        "total_fixed_cost": monthly_fixed,
        "total_variable_cost": monthly_variable,
        "depreciation_monthly": depreciation,
        "ingredient_cost_per_order": ingredient_per_order,
        "packaging_cost_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_fee_per_order": platform_per_order,
        "unit_contribution": unit_contribution,
        "category_contributions": category_contributions,
        "break_even_orders_per_day": break_even_orders,
        "break_even_revenue_monthly": break_even_revenue,
        "profit_scenarios": profit_scenarios,
        "ingredient_bulk_discount": ingredient_discount,
        "platform_fee_rebate": rebate,
        "forecast_parameters": params,
        "fluctuation_curves": prediction_results.get("fluctuation_curves", {}),
        "conversion_stages": prediction_results.get("conversion_stages", []),
    }


def _build_suggestions(project: Project, analysis: Dict[str, Any]) -> List[str]:
    suggestions: List[str] = []
    net = analysis["net_profit"]
    if net <= 0:
        suggestions.append(
            "Net profit is negative under current assumptions; the store is not "
            "financially viable without changes to price, traffic or cost structure."
        )

    margin = analysis["gross_profit_margin"]
    if margin < BENCHMARKS["gross_profit_margin"]:
        suggestions.append(
            f"Gross profit margin {margin:.1%} is below the benchmark "
            f"{BENCHMARKS['gross_profit_margin']:.0%}; negotiate ingredient prices or "
            "adjust the menu price structure."
        )

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]:
        suggestions.append(
            "Ingredient cost ratio is above benchmark; consider bulk purchasing "
            "agreements to unlock the ingredient discount tiers."
        )

    revenue = analysis["monthly_revenue"]
    if revenue > 0:
        rent_ratio = project.monthly_rent / revenue
        if rent_ratio > BENCHMARKS["rent_to_revenue"]:
            suggestions.append(
                f"Rent accounts for {rent_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['rent_to_revenue']:.0%}); review the lease or location."
            )
        labor_ratio = project.monthly_labor_cost / revenue
        if labor_ratio > BENCHMARKS["labor_to_revenue"]:
            suggestions.append(
                f"Labor cost accounts for {labor_ratio:.1%} of revenue (benchmark "
                f"{BENCHMARKS['labor_to_revenue']:.0%}); optimize shift scheduling."
            )

    payback = analysis["payback_period_months"]
    if math.isinf(payback):
        suggestions.append("The investment is not recovered under current assumptions.")
    elif payback > BENCHMARKS["payback_months"]:
        suggestions.append(
            f"Payback period {payback:.1f} months exceeds the "
            f"{BENCHMARKS['payback_months']:.0f}-month benchmark."
        )

    if project.conversion_rate < BENCHMARKS["conversion_rate"]:
        suggestions.append(
            "Order conversion rate is below benchmark; invest in product presentation, "
            "promotions or delivery platform visibility."
        )

    be_orders = analysis["break_even_orders_per_day"]
    predicted = analysis["predicted_daily_orders"]
    if math.isinf(be_orders):
        suggestions.append("Unit contribution is not positive; break-even cannot be reached.")
    elif predicted < be_orders:
        suggestions.append(
            f"Predicted orders ({predicted:.1f}/day) are below break-even "
            f"({be_orders:.1f}/day)."
        )

    if not suggestions:
        suggestions.append(
            "Key metrics are within industry benchmarks; the store is feasible under "
            "current assumptions."
        )
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by their impact on monthly net profit and produce suggestions.

    Each factor is raised and lowered by 10%; the impact is the average absolute
    change of monthly net profit. Forecast parameters are taken from
    ``analysis_results["forecast_parameters"]`` when present.
    """
    params = {
        key: float(value)
        for key, value in dict(analysis_results.get("forecast_parameters", {}) or {}).items()
        if key in PARAMETER_FACTORS
    }

    _, base_analysis = _run_model(project, params)

    impacts: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        up = _net_profit_with(project.copy_with(**{factor: base_value * (1 + SENSITIVITY_STEP)}), params)
        down = _net_profit_with(project.copy_with(**{factor: base_value * (1 - SENSITIVITY_STEP)}), params)
        impacts.append((factor, abs(up - down) / 2.0))

    for factor in PARAMETER_FACTORS:
        base_value = params.get(factor, _PARAMETER_DEFAULTS[factor])
        up_params = dict(params)
        down_params = dict(params)
        up_params[factor] = base_value * (1 + SENSITIVITY_STEP)
        down_params[factor] = base_value * (1 - SENSITIVITY_STEP)
        up = _net_profit_with(project, up_params)
        down = _net_profit_with(project, down_params)
        impacts.append((factor, abs(up - down) / 2.0))

    impacts.sort(key=lambda item: item[1], reverse=True)
    sensitivity = [(name, round(value, 2)) for name, value in impacts]

    suggestions = _build_suggestions(project, base_analysis)
    if sensitivity:
        suggestions.append(
            f"Most sensitive factor: {sensitivity[0][0]} (average monthly net profit "
            f"impact {sensitivity[0][1]:,.2f} per 10% change)."
        )

    return {"suggestions": suggestions, "sensitivity_analysis": sensitivity}
