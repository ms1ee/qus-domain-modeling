"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Optional, Tuple

from ..core.project_models import Project
from ..core.validation import INDUSTRY_BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
PAYBACK_CAP_MONTHS = 999.0
BREAK_EVEN_CAP_ORDERS = 999999.0
SENSITIVITY_SWING = 0.10

# Tiered cost structures: (monthly revenue threshold, discount).
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (150000.0, 0.03),
    (300000.0, 0.06),
)
# Delivery / platform fee subsidies once monthly revenue reaches a threshold.
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = (
    (200000.0, 0.10),
    (400000.0, 0.20),
)

SENSITIVITY_FACTORS: Tuple[str, ...] = (
    "daily_customers",
    "conversion_rate",
    "avg_item_price",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
    "initial_investment",
)

ADVICE_BY_METRIC: Dict[str, str] = {
    "ingredient_cost_ratio": "negotiate bulk purchasing and tighten portioning or menu pricing",
    "packaging_cost_ratio": "switch to lower-cost packaging or reduce packaging per order",
    "labor_cost_ratio": "align staffing rosters with peak demand periods",
    "rent_cost_ratio": "renegotiate the lease or consider a smaller unit",
    "marketing_cost_ratio": "focus promotions on high-margin categories",
    "conversion_rate": "improve storefront visibility and menu display",
    "gross_profit_margin": "raise the average item price or reduce ingredient cost",
    "net_profit_margin": "reduce fixed costs or increase order volume",
    "payback_period_months": "reduce the initial investment or raise net profit",
}


def _tier_discount(value: float, tiers: Tuple[Tuple[float, float], ...]) -> float:
    discount = 0.0
    for threshold, rate in tiers:
        if value >= threshold:
            discount = rate
    return discount


def customer_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    subsidy = min(max(project.subsidy_rate, 0.0), 0.99)
    return project.avg_item_price * (1.0 - subsidy)


def monthly_financials(project: Project, daily_orders: float) -> Dict[str, float]:
    """Monthly revenue, cost and profit for a given average daily order volume."""
    daily = max(0.0, float(daily_orders))
    unit_price = customer_unit_price(project)
    monthly_orders = daily * DAYS_PER_MONTH
    revenue = monthly_orders * unit_price

    ingredient_discount = _tier_discount(revenue, INGREDIENT_BULK_TIERS)
    platform_discount = _tier_discount(revenue, DELIVERY_SUBSIDY_TIERS)
    ingredient_rate = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    platform_rate = project.platform_fee_rate * (1.0 - platform_discount)

    ingredient_cost = revenue * ingredient_rate
    packaging_cost = revenue * project.packaging_cost_ratio
    commission_cost = revenue * project.commission_rate
    platform_fee_cost = revenue * platform_rate
    variable_total = ingredient_cost + packaging_cost + commission_cost + platform_fee_cost
    variable_ratio = ingredient_rate + project.packaging_cost_ratio + project.commission_rate + platform_rate

    rent_cost = project.monthly_rent
    labor_cost = project.monthly_labor_cost
    marketing_cost = project.monthly_marketing_cost
    depreciation_cost = project.initial_investment / DEPRECIATION_MONTHS
    fixed_total = rent_cost + labor_cost + marketing_cost + depreciation_cost

    gross_profit = revenue - ingredient_cost - packaging_cost
    net_profit = revenue - variable_total - fixed_total
    gross_margin = gross_profit / revenue if revenue > 0 else 0.0

    return {
        "daily_orders": daily,
        "customer_unit_price": unit_price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "ingredient_cost": ingredient_cost,
        "packaging_cost": packaging_cost,
        "commission_cost": commission_cost,
        "platform_fee_cost": platform_fee_cost,
        "rent_cost": rent_cost,
        "labor_cost": labor_cost,
        "marketing_cost": marketing_cost,
        "depreciation_cost": depreciation_cost,
        "monthly_variable_cost": variable_total,
        "monthly_fixed_cost": fixed_total,
        "monthly_total_cost": variable_total + fixed_total,
        "variable_cost_ratio": variable_ratio,
        "gross_profit": gross_profit,
        "gross_profit_margin": gross_margin,
        "net_profit": net_profit,
        "net_profit_margin": net_profit / revenue if revenue > 0 else 0.0,
    }


def _payback_months(investment: float, monthly_net_profit: float) -> float:
    if investment <= 0:
        return 0.0
    if monthly_net_profit <= 0:
        return PAYBACK_CAP_MONTHS
    return min(investment / monthly_net_profit, PAYBACK_CAP_MONTHS)


def find_break_even_daily_orders(project: Project) -> float:
    """Smallest average daily order volume at which monthly net profit >= 0."""

    def net(orders: float) -> float:
        return monthly_financials(project, orders)["net_profit"]

    if net(0.0) >= 0:
        return 0.0
    high = 1.0
    while net(high) < 0:
        high *= 2.0
        if high > BREAK_EVEN_CAP_ORDERS:
            return BREAK_EVEN_CAP_ORDERS
    low = 0.0
    for _ in range(100):
        mid = (low + high) / 2.0
        if net(mid) >= 0:
            high = mid
        else:
            low = mid
    return high


def analyze_costs_and_profits(project: Project, prediction_results: Optional[Dict[str, object]]) -> Dict[str, object]:
    """Cost structure, contribution margin, profitability and payback analysis."""
    if not prediction_results or "predicted_daily_orders" not in prediction_results:
        prediction_results = predict_daily_orders(project)
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))

    fin = monthly_financials(project, daily_orders)
    variable_ratio = fin["variable_cost_ratio"]
    unit_contribution = fin["customer_unit_price"] * (1.0 - variable_ratio)
    break_even = find_break_even_daily_orders(project)

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": float(project.avg_item_price),
        "customer_unit_price": fin["customer_unit_price"],
        "monthly_orders": fin["monthly_orders"],
        "monthly_revenue": fin["monthly_revenue"],
        "monthly_variable_cost": fin["monthly_variable_cost"],
        "monthly_fixed_cost": fin["monthly_fixed_cost"],
        "monthly_total_cost": fin["monthly_total_cost"],
        "variable_cost_breakdown": {
            "ingredient_cost": fin["ingredient_cost"],
            "packaging_cost": fin["packaging_cost"],
            "commission_cost": fin["commission_cost"],
            "platform_fee_cost": fin["platform_fee_cost"],
        },
        "fixed_cost_breakdown": {
            "rent_cost": fin["rent_cost"],
            "labor_cost": fin["labor_cost"],
            "marketing_cost": fin["marketing_cost"],
            "depreciation_cost": fin["depreciation_cost"],
        },
        "variable_cost_ratio": variable_ratio,
        "unit_contribution": unit_contribution,
        "contribution_margin_ratio": 1.0 - variable_ratio,
        "gross_profit_margin": fin["gross_profit_margin"],
        "net_profit": fin["net_profit"],
        "net_profit_margin": fin["net_profit_margin"],
        "payback_period_months": _payback_months(project.initial_investment, fin["net_profit"]),
        "break_even_daily_orders": break_even,
        "break_even_monthly_revenue": break_even * DAYS_PER_MONTH * fin["customer_unit_price"],
        "safety_margin": (daily_orders - break_even) / daily_orders if daily_orders > 0 else 0.0,
    }


def _base_orders(project: Project, analysis_results: Optional[Dict[str, object]]) -> float:
    if analysis_results and "predicted_daily_orders" in analysis_results:
        return max(0.0, float(analysis_results["predicted_daily_orders"]))
    return max(0.0, float(predict_daily_orders(project)["predicted_daily_orders"]))


def _net_profit_with(project: Project, field_name: str, value: float) -> float:
    variant = replace(project, **{field_name: value})
    prediction = predict_daily_orders(variant)
    return float(
        monthly_financials(variant, prediction["predicted_daily_orders"])["net_profit"]
    )


def compare_with_benchmarks(project: Project, analysis_results: Optional[Dict[str, object]]) -> List[Dict[str, object]]:
    """Compare key metrics against industry benchmarks."""
    orders = _base_orders(project, analysis_results)
    fin = monthly_financials(project, orders)
    revenue = fin["monthly_revenue"]

    def share_of_revenue(amount: float) -> float:
        return amount / revenue if revenue > 0 else 0.0

    payback = _payback_months(project.initial_investment, fin["net_profit"])
    metrics = [
        ("ingredient_cost_ratio", project.ingredient_cost_ratio, True, False),
        ("packaging_cost_ratio", project.packaging_cost_ratio, True, False),
        ("labor_cost_ratio", share_of_revenue(project.monthly_labor_cost), True, False),
        ("rent_cost_ratio", share_of_revenue(project.monthly_rent), True, False),
        ("marketing_cost_ratio", share_of_revenue(project.monthly_marketing_cost), True, False),
        ("conversion_rate", project.conversion_rate, True, True),
        ("gross_profit_margin", fin["gross_profit_margin"], True, True),
        ("net_profit_margin", fin["net_profit_margin"], True, True),
        ("payback_period_months", payback, False, False),
    ]

    comparisons: List[Dict[str, object]] = []
    for metric, value, is_percent, higher_is_better in metrics:
        benchmark = INDUSTRY_BENCHMARKS[metric]
        passed = value >= benchmark if higher_is_better else value <= benchmark
        comparisons.append(
            {
                "metric": metric,
                "value": float(value),
                "benchmark": float(benchmark),
                "higher_is_better": higher_is_better,
                "is_percent": is_percent,
                "passed": bool(passed),
            }
        )
    return comparisons


def _format_metric(value: float, is_percent: bool) -> str:
    return f"{value:.2%}" if is_percent else f"{value:.1f} months"


def perform_sensitivity_analysis(project: Project, analysis_results: Optional[Dict[str, object]]) -> Dict[str, object]:
    """Rank input factors by net-profit swing and generate improvement suggestions.

    Returns:
        {
          "suggestions": list[str],
          "sensitivity_analysis": list[(factor name, impact)] sorted by impact desc
        }
        Impact is the monthly net profit swing (currency) when the factor moves
        by +/-10% around its current value.
    """
    orders = _base_orders(project, analysis_results)
    fin = monthly_financials(project, orders)

    ranking: List[Tuple[str, float]] = []
    for field_name in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, field_name))
        high = _net_profit_with(project, field_name, base_value * (1.0 + SENSITIVITY_SWING))
        low = _net_profit_with(project, field_name, base_value * (1.0 - SENSITIVITY_SWING))
        ranking.append((field_name, round(abs(high - low), 2)))
    ranking.sort(key=lambda item: item[1], reverse=True)

    suggestions: List[str] = []
    for item in compare_with_benchmarks(project, analysis_results):
        if item["passed"]:
            continue
        metric = str(item["metric"])
        benchmark_text = _format_metric(float(item["benchmark"]), bool(item["is_percent"]))
        value_text = _format_metric(float(item["value"]), bool(item["is_percent"]))
        suggestions.append(
            f"{metric} is {value_text} versus a benchmark of {benchmark_text}; "
            f"{ADVICE_BY_METRIC.get(metric, 'review this cost driver')}."
        )

    if fin["net_profit"] < 0:
        suggestions.append(
            "Monthly net profit is negative under current assumptions; the store is loss-making."
        )
    break_even = find_break_even_daily_orders(project)
    if orders > 0:
        if break_even >= BREAK_EVEN_CAP_ORDERS:
            suggestions.append("The store never reaches break-even under current cost parameters.")
        elif break_even >= orders:
            suggestions.append(
                f"Predicted orders ({orders:.1f}/day) are below the break-even point "
                f"({break_even:.1f}/day); the store is not viable as configured."
            )
        elif break_even > 0.8 * orders:
            suggestions.append(
                f"Safety margin is under 20% (break-even {break_even:.1f} vs predicted "
                f"{orders:.1f} orders/day); protect traffic and conversion."
            )
    if project.subsidy_rate > 0.10:
        suggestions.append(
            f"Platform subsidy of {project.subsidy_rate:.1%} reduces customer unit price substantially; "
            "negotiate a lower subsidy or offset it with menu pricing."
        )
    if ranking and ranking[0][1] > 0:
        top = ", ".join(name for name, _ in ranking[:3])
        suggestions.append(
            f"Most sensitive factors: {top}. Monitor and manage these variables closely."
        )
    if not suggestions:
        suggestions.append("All monitored metrics meet industry benchmarks.")

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranking,
    }
