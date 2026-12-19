"""Cost structure, profit, break-even, contribution and sensitivity analysis."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..core.benchmarks import BENCHMARKS
from ..core.project_models import Project
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
NO_PAYBACK_MONTHS = 999.0
SENSITIVITY_STEP = 0.10

# (monthly revenue threshold, ingredient discount rate) - bulk purchasing tiers.
INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = (
    (300_000.0, 0.03),
    (600_000.0, 0.06),
)
BREAK_EVEN_SCENARIO_SCALES: Tuple[float, ...] = (0.5, 0.75, 1.0, 1.25, 1.5)

# Entry-form parameters that are analysed for sensitivity, in input order.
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
FACTOR_LABELS: Dict[str, str] = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customer traffic",
    "conversion_rate": "In-store conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "initial_investment": "Initial investment",
}


def _ingredient_discount(monthly_revenue: float) -> float:
    discount = 0.0
    for threshold, rate in INGREDIENT_TIERS:
        if monthly_revenue >= threshold:
            discount = rate
    return discount


def compute_payback_months(initial_investment: float, monthly_net_profit: float) -> float:
    """Payback period in months; never None, capped at NO_PAYBACK_MONTHS."""
    if initial_investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return NO_PAYBACK_MONTHS
    return min(initial_investment / monthly_net_profit, NO_PAYBACK_MONTHS)


def build_cost_model(project: Project, daily_orders: float, unit_price: float) -> Dict[str, float]:
    """Compute the fixed/variable cost structure and profit figures for a volume and price."""
    daily = max(0.0, float(daily_orders))
    price = max(0.0, float(unit_price))
    monthly_orders = daily * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    discount = _ingredient_discount(monthly_revenue)
    ingredient_per_order = price * project.ingredient_cost_ratio * (1.0 - discount)
    packaging_per_order = price * project.packaging_cost_ratio
    commission_per_order = price * project.commission_rate
    platform_per_order = price * project.platform_fee_rate
    variable_per_order = (
        ingredient_per_order + packaging_per_order + commission_per_order + platform_per_order
    )
    unit_contribution = price - variable_per_order
    contribution_ratio = unit_contribution / price if price > 0 else 0.0

    monthly_depreciation = project.initial_investment / DEPRECIATION_MONTHS
    monthly_fixed = (
        project.monthly_rent
        + project.monthly_labor_cost
        + project.monthly_marketing_cost
        + monthly_depreciation
    )
    monthly_ingredient = ingredient_per_order * monthly_orders
    monthly_packaging = packaging_per_order * monthly_orders
    monthly_commission = commission_per_order * monthly_orders
    monthly_platform = platform_per_order * monthly_orders
    monthly_variable = variable_per_order * monthly_orders

    monthly_gross_profit = monthly_revenue - (monthly_ingredient + monthly_packaging)
    gross_margin = monthly_gross_profit / monthly_revenue if monthly_revenue > 0 else 0.0
    monthly_net = monthly_revenue - monthly_variable - monthly_fixed
    net_margin = monthly_net / monthly_revenue if monthly_revenue > 0 else 0.0

    if unit_contribution > 0:
        break_even_monthly_orders = monthly_fixed / unit_contribution
        break_even_daily_orders = break_even_monthly_orders / DAYS_PER_MONTH
        break_even_monthly_revenue = break_even_monthly_orders * price
    else:
        break_even_monthly_orders = math.inf
        break_even_daily_orders = math.inf
        break_even_monthly_revenue = math.inf

    return {
        "daily_orders": daily,
        "monthly_orders": monthly_orders,
        "unit_price": price,
        "monthly_revenue": monthly_revenue,
        "ingredient_discount": discount,
        "ingredient_cost_per_order": ingredient_per_order,
        "packaging_cost_per_order": packaging_per_order,
        "commission_per_order": commission_per_order,
        "platform_fee_per_order": platform_per_order,
        "variable_cost_per_order": variable_per_order,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": contribution_ratio,
        "monthly_rent": project.monthly_rent,
        "monthly_labor_cost": project.monthly_labor_cost,
        "monthly_marketing_cost": project.monthly_marketing_cost,
        "monthly_depreciation": monthly_depreciation,
        "monthly_fixed_cost": monthly_fixed,
        "monthly_ingredient_cost": monthly_ingredient,
        "monthly_packaging_cost": monthly_packaging,
        "monthly_commission": monthly_commission,
        "monthly_platform_fee": monthly_platform,
        "monthly_variable_cost": monthly_variable,
        "monthly_gross_profit": monthly_gross_profit,
        "gross_profit_margin": gross_margin,
        "monthly_net_profit": monthly_net,
        "net_profit_margin": net_margin,
        "break_even_monthly_orders": break_even_monthly_orders,
        "break_even_daily_orders": break_even_daily_orders,
        "break_even_monthly_revenue": break_even_monthly_revenue,
    }


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute headline KPIs from a forecast.

    Keys: predicted_daily_orders, avg_item_price (customer unit price after
    subsidy), gross_profit_margin (ratio), net_profit (monthly, currency units),
    payback_period_months. No value is None.
    """
    daily = float(prediction_results["daily_orders"])
    unit_price = float(prediction_results["customer_unit_price"])
    model = build_cost_model(project, daily, unit_price)
    payback = compute_payback_months(project.initial_investment, model["monthly_net_profit"])
    return {
        "predicted_daily_orders": daily,
        "avg_item_price": unit_price,
        "gross_profit_margin": float(model["gross_profit_margin"]),
        "net_profit": float(model["monthly_net_profit"]),
        "payback_period_months": float(payback),
    }


def compute_break_even(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Break-even figures and profit scenarios across order volume levels."""
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    model = build_cost_model(project, daily, price)

    be_daily = model["break_even_daily_orders"]
    if math.isfinite(be_daily) and daily > 0:
        safety_margin = 1.0 - be_daily / daily
    else:
        safety_margin = -1.0

    scenarios: List[Dict[str, float]] = []
    for scale in BREAK_EVEN_SCENARIO_SCALES:
        scenario = build_cost_model(project, daily * scale, price)
        scenarios.append(
            {
                "scale": scale,
                "daily_orders": daily * scale,
                "monthly_revenue": scenario["monthly_revenue"],
                "monthly_net_profit": scenario["monthly_net_profit"],
            }
        )

    return {
        "predicted_daily_orders": daily,
        "unit_price": price,
        "unit_contribution": model["unit_contribution"],
        "monthly_fixed_cost": model["monthly_fixed_cost"],
        "break_even_daily_orders": be_daily,
        "break_even_monthly_orders": model["break_even_monthly_orders"],
        "break_even_monthly_revenue": model["break_even_monthly_revenue"],
        "safety_margin": safety_margin,
        "scenarios": scenarios,
    }


def category_contribution(project: Project, analysis_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Unit contribution of each category (before ingredient tier discounts)."""
    base_price = float(analysis_results["avg_item_price"])
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    total = sum(project.categories.values()) or 1.0
    rows: List[Dict[str, Any]] = []
    for name, ratio in project.categories.items():
        price = base_price * project.category_price_index.get(name, 1.0)
        contribution = price * (1.0 - variable_ratio)
        rows.append(
            {
                "category": name,
                "proportion": ratio / total,
                "unit_price": price,
                "unit_contribution": contribution,
                "contribution_margin_ratio": (contribution / price) if price > 0 else 0.0,
            }
        )
    return rows


def _build_suggestions(project: Project, analysis_results: Dict[str, Any]) -> List[str]:
    daily = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    model = build_cost_model(project, daily, price)
    break_even = compute_break_even(project, analysis_results)
    payback = compute_payback_months(project.initial_investment, model["monthly_net_profit"])
    revenue = model["monthly_revenue"]

    def pct(value: float) -> str:
        return f"{value:.1%}"

    candidates: List[Tuple[int, str]] = []

    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]:
        candidates.append(
            (
                1,
                f"Ingredient cost ratio is {pct(project.ingredient_cost_ratio)} against a benchmark of "
                f"{pct(BENCHMARKS['ingredient_cost_ratio'])}: renegotiate supplier contracts, "
                "consolidate purchasing to reach the bulk discount tiers, and tighten portion control.",
            )
        )
    if revenue > 0:
        net_margin = model["monthly_net_profit"] / revenue
        if net_margin < BENCHMARKS["net_profit_margin"]:
            candidates.append(
                (
                    1,
                    f"Net profit margin is {pct(net_margin)} against a benchmark of "
                    f"{pct(BENCHMARKS['net_profit_margin'])}: focus on the top-ranked sensitivity "
                    "factors to lift profit.",
                )
            )
        labor_ratio = model["monthly_labor_cost"] / revenue
        if labor_ratio > BENCHMARKS["labor_cost_ratio"]:
            candidates.append(
                (
                    2,
                    f"Labor cost is {pct(labor_ratio)} of revenue against a benchmark of "
                    f"{pct(BENCHMARKS['labor_cost_ratio'])}: align shift schedules with the "
                    "weekend and holiday order peaks.",
                )
            )
        rent_ratio = model["monthly_rent"] / revenue
        if rent_ratio > BENCHMARKS["rent_cost_ratio"]:
            candidates.append(
                (
                    3,
                    f"Rent is {pct(rent_ratio)} of revenue against a benchmark of "
                    f"{pct(BENCHMARKS['rent_cost_ratio'])}: review the lease terms or relocate "
                    "to a lower-cost location.",
                )
            )
        marketing_ratio = model["monthly_marketing_cost"] / revenue
        if marketing_ratio > BENCHMARKS["marketing_cost_ratio"]:
            candidates.append(
                (
                    3,
                    f"Marketing spend is {pct(marketing_ratio)} of revenue against a benchmark of "
                    f"{pct(BENCHMARKS['marketing_cost_ratio'])}: shift promotions toward "
                    "high-conversion channels.",
                )
            )
    if payback > BENCHMARKS["payback_period_months"]:
        candidates.append(
            (
                2,
                f"Payback period is {payback:.1f} months against a benchmark of "
                f"{BENCHMARKS['payback_period_months']:.0f}: reduce the initial investment or "
                "increase monthly net profit.",
            )
        )
    if project.conversion_rate < BENCHMARKS["conversion_rate"]:
        candidates.append(
            (
                2,
                f"In-store conversion rate is {pct(project.conversion_rate)} against a benchmark of "
                f"{pct(BENCHMARKS['conversion_rate'])}: improve menu presentation and "
                "category mix to raise conversion.",
            )
        )
    if break_even["safety_margin"] < BENCHMARKS["safety_margin"]:
        candidates.append(
            (
                2,
                f"Safety margin above break-even is {pct(break_even['safety_margin'])} against a "
                f"benchmark of {pct(BENCHMARKS['safety_margin'])}: protect daily traffic to "
                "avoid falling into a loss-making range.",
            )
        )
    if project.subsidy_rate > 0:
        candidates.append(
            (
                3,
                f"Platform subsidy is {pct(project.subsidy_rate)} with price elasticity "
                f"{project.price_elasticity:.2f}: verify that the extra order volume outweighs "
                "the discount before extending it.",
            )
        )

    candidates.sort(key=lambda item: item[0])
    selected = [text for _, text in candidates[:5]]

    generic = [
        "Track daily orders against the weekday, weekend and holiday curves and schedule "
        "staff and inventory accordingly.",
        "Review the category mix each quarter to strengthen the category match factor.",
        "Negotiate with suppliers on the top three sensitivity factors, since they have the "
        "largest effect on net profit.",
        "Monitor monthly break-even volume and review cost lines whenever it rises.",
    ]
    for text in generic:
        if len(selected) >= 3:
            break
        selected.append(text)
    return selected


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Rank entry-form parameters by their impact on monthly net profit.

    Each parameter is increased by SENSITIVITY_STEP (10%) and the forecast and
    cost model are re-run. The impact is the absolute change in monthly net
    profit expressed as a percentage of the baseline profit magnitude.

    Returns keys:
        "suggestions": list[str] (3-5 improvement areas),
        "sensitivity_analysis": list of (factor label, impact %) sorted by impact (descending),
        "input_order_factors": list of (factor label, impact %) in input order.
    """
    baseline = float(analysis_results["net_profit"])
    scale = max(abs(baseline), 1.0)

    impacts: Dict[str, float] = {}
    for field_name in SENSITIVITY_FACTORS:
        original = float(getattr(project, field_name))
        scenario = project.copy_with(**{field_name: original * (1.0 + SENSITIVITY_STEP)})
        forecast = predict_daily_orders(scenario)
        model = build_cost_model(scenario, forecast["daily_orders"], forecast["customer_unit_price"])
        delta = model["monthly_net_profit"] - baseline
        impacts[field_name] = abs(delta) / scale * 100.0

    ranking = sorted(SENSITIVITY_FACTORS, key=lambda name: -impacts[name])
    sensitivity_pairs = [(FACTOR_LABELS[name], impacts[name]) for name in ranking]
    input_order_pairs = [(FACTOR_LABELS[name], impacts[name]) for name in SENSITIVITY_FACTORS]

    return {
        "suggestions": _build_suggestions(project, analysis_results),
        "sensitivity_analysis": sensitivity_pairs,
        "input_order_factors": input_order_pairs,
    }
