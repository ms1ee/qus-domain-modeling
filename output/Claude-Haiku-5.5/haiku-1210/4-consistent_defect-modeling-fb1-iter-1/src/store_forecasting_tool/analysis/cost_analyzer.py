"""Cost structure, profitability, break-even and sensitivity analysis."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Sequence, Tuple

from ..core.project_models import FIELD_LABELS, Project
from .benchmarks import benchmark_status, get_benchmark
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60  # equipment depreciated over five years
SENSITIVITY_SHIFT = 0.10
# Finite sentinel returned as payback period when the store never pays back.
NEVER_PAYBACK_MONTHS = 999.0

# (monthly order threshold, discount rate) for bulk ingredient purchasing.
INGREDIENT_BULK_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.0),
    (6000.0, 0.03),
    (9000.0, 0.06),
)
# (monthly order threshold, rebate on platform fee) for delivery subsidy thresholds.
DELIVERY_SUBSIDY_TIERS: Tuple[Tuple[float, float], ...] = (
    (0.0, 0.0),
    (5000.0, 0.20),
    (8000.0, 0.35),
)

# Parameters for sensitivity analysis, in the fixed order in which they are entered.
SENSITIVITY_FACTORS: Tuple[Tuple[str, str], ...] = (
    ("longitude", FIELD_LABELS["longitude"]),
    ("latitude", FIELD_LABELS["latitude"]),
    ("avg_item_price", FIELD_LABELS["avg_item_price"]),
    ("daily_customers", FIELD_LABELS["daily_customers"]),
    ("conversion_rate", FIELD_LABELS["conversion_rate"]),
    ("ingredient_cost_ratio", FIELD_LABELS["ingredient_cost_ratio"]),
    ("packaging_cost_ratio", FIELD_LABELS["packaging_cost_ratio"]),
    ("monthly_rent", FIELD_LABELS["monthly_rent"]),
    ("monthly_labor_cost", FIELD_LABELS["monthly_labor_cost"]),
    ("monthly_marketing_cost", FIELD_LABELS["monthly_marketing_cost"]),
    ("commission_rate", FIELD_LABELS["commission_rate"]),
    ("platform_fee_rate", FIELD_LABELS["platform_fee_rate"]),
    ("subsidy_rate", FIELD_LABELS["subsidy_rate"]),
    ("price_elasticity", FIELD_LABELS["price_elasticity"]),
    ("category_influence", FIELD_LABELS["category_influence"]),
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _tier_rate(value: float, tiers: Sequence[Tuple[float, float]]) -> float:
    rate = 0.0
    for threshold, tier_rate in tiers:
        if value >= threshold:
            rate = tier_rate
    return rate


def analyze_costs_and_profits(project: Project, prediction_results: Dict[str, Any]) -> Dict[str, Any]:
    """Compute monthly revenue, cost structure, KPIs and break-even figures."""
    price = float(prediction_results.get(
        "customer_unit_price", project.avg_item_price * (1.0 - project.subsidy_rate)))
    orders_per_day = float(prediction_results["average_daily_orders"])
    monthly_orders = orders_per_day * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_discount = _tier_rate(monthly_orders, INGREDIENT_BULK_TIERS)
    delivery_rebate = _tier_rate(monthly_orders, DELIVERY_SUBSIDY_TIERS)

    ingredient_ratio = project.ingredient_cost_ratio * (1.0 - ingredient_discount)
    packaging_ratio = project.packaging_cost_ratio
    commission_ratio = project.commission_rate
    platform_ratio = project.platform_fee_rate * (1.0 - delivery_rebate)
    variable_ratio = ingredient_ratio + packaging_ratio + commission_ratio + platform_ratio

    variable_cost_per_order = price * variable_ratio
    contribution_per_order = price - variable_cost_per_order
    contribution_margin_ratio = _safe_div(contribution_per_order, price)

    depreciation = project.initial_investment / DEPRECIATION_MONTHS
    fixed_breakdown = {
        "rent": project.monthly_rent,
        "core_labor": project.monthly_labor_cost,
        "marketing": project.monthly_marketing_cost,
        "equipment_depreciation": depreciation,
    }
    monthly_fixed = sum(fixed_breakdown.values())

    variable_breakdown = {
        "ingredients": monthly_revenue * ingredient_ratio,
        "packaging": monthly_revenue * packaging_ratio,
        "commission": monthly_revenue * commission_ratio,
        "platform_fee": monthly_revenue * platform_ratio,
    }
    monthly_variable = sum(variable_breakdown.values())

    cost_of_goods = variable_breakdown["ingredients"] + variable_breakdown["packaging"]
    gross_profit = monthly_revenue - cost_of_goods
    gross_profit_margin = _safe_div(gross_profit, monthly_revenue)

    net_profit = monthly_revenue - monthly_variable - monthly_fixed
    net_profit_margin = _safe_div(net_profit, monthly_revenue)

    if project.initial_investment <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = min(project.initial_investment / net_profit, NEVER_PAYBACK_MONTHS)
    else:
        payback = NEVER_PAYBACK_MONTHS

    if contribution_per_order > 0:
        break_even_orders_per_day = monthly_fixed / (DAYS_PER_MONTH * contribution_per_order)
    else:
        break_even_orders_per_day = float("inf")
    if contribution_margin_ratio > 0:
        break_even_monthly_revenue = monthly_fixed / contribution_margin_ratio
    else:
        break_even_monthly_revenue = float("inf")

    return {
        "predicted_daily_orders": orders_per_day,
        "avg_item_price": price,
        "gross_profit_margin": gross_profit_margin,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "monthly_fixed_costs": monthly_fixed,
        "monthly_variable_costs": monthly_variable,
        "fixed_cost_breakdown": fixed_breakdown,
        "variable_cost_breakdown": variable_breakdown,
        "ingredient_cost_ratio_effective": ingredient_ratio,
        "ingredient_discount_rate": ingredient_discount,
        "delivery_rebate_rate": delivery_rebate,
        "variable_cost_ratio": variable_ratio,
        "variable_cost_per_order": variable_cost_per_order,
        "contribution_per_order": contribution_per_order,
        "contribution_margin_ratio": contribution_margin_ratio,
        "break_even_orders_per_day": break_even_orders_per_day,
        "break_even_monthly_revenue": break_even_monthly_revenue,
        "net_profit_margin": net_profit_margin,
        "initial_investment": project.initial_investment,
    }


def _net_profit_with(project: Project, attribute: str, value: float) -> float:
    clone = copy.copy(project)
    clone.categories = dict(project.categories)
    setattr(clone, attribute, value)
    prediction = predict_daily_orders(clone)
    return float(analyze_costs_and_profits(clone, prediction)["net_profit"])


def _build_suggestions(project: Project, analysis: Dict[str, Any],
                       impacts: List[Tuple[str, float]]) -> List[str]:
    suggestions: List[str] = []
    revenue = analysis["monthly_revenue"]

    def share(amount: float) -> float:
        return _safe_div(amount, revenue) if revenue > 0 else float("inf")

    labor_ratio = share(analysis["fixed_cost_breakdown"]["core_labor"])
    rent_ratio = share(analysis["fixed_cost_breakdown"]["rent"])
    ingredient_ratio = analysis["ingredient_cost_ratio_effective"]
    net_margin = analysis["net_profit_margin"]
    payback = analysis["payback_period_months"]

    if benchmark_status("labor_cost_ratio", labor_ratio) == "above":
        bench = get_benchmark("labor_cost_ratio")
        suggestions.append(
            f"[Labor] Core labor is {labor_ratio:.1%} of revenue (benchmark "
            f"{bench.min_range:.0%}-{bench.max_range:.0%}); optimize shift scheduling and cross-train staff."
        )
    if benchmark_status("ingredient_cost_ratio", ingredient_ratio) == "above":
        bench = get_benchmark("ingredient_cost_ratio")
        suggestions.append(
            f"[Procurement] Effective ingredient cost is {ingredient_ratio:.1%} of price (benchmark "
            f"{bench.min_range:.0%}-{bench.max_range:.0%}); negotiate bulk contracts and reduce waste."
        )
    if benchmark_status("rent_cost_ratio", rent_ratio) == "above":
        bench = get_benchmark("rent_cost_ratio")
        suggestions.append(
            f"[Rent] Rent is {rent_ratio:.1%} of revenue (benchmark {bench.min_range:.0%}-"
            f"{bench.max_range:.0%}); consider lease renegotiation or a smaller footprint."
        )
    if benchmark_status("conversion_rate", project.conversion_rate) == "below":
        suggestions.append(
            f"[Conversion] In-store conversion of {project.conversion_rate:.1%} is below benchmark; "
            "improve menu presentation, signage and combo offers to lift conversion."
        )
    if benchmark_status("net_profit_margin", net_margin) == "below" or net_margin < 0:
        suggestions.append(
            f"[Profitability] Net profit margin is {net_margin:.1%}; review pricing and the variable cost structure."
        )
    if benchmark_status("payback_period_months", payback) == "above":
        suggestions.append(
            "[Investment] Payback period exceeds the benchmark or the store never pays back; "
            "reduce initial investment or raise the order volume."
        )
    if project.subsidy_rate > 0.10:
        suggestions.append(
            f"[Subsidy] Platform subsidy of {project.subsidy_rate:.0%} cuts unit price; limit subsidy depth "
            "to campaign periods to protect margin."
        )
    if impacts:
        top_name, top_value = max(impacts, key=lambda item: item[1])
        top_label = FIELD_LABELS.get(top_name, top_name)
        suggestions.append(
            f"[Sensitivity] Net profit is most sensitive to '{top_label}'; "
            "monitor and control this factor closely."
        )

    fillers = [
        "[Operations] Track the weekday, weekend and holiday curves to align staffing with demand peaks.",
        "[Menu] Keep the main category near the 45% share target to maximize category match.",
        "[Platform] Monitor commission and platform fee tiers to qualify for delivery subsidy rebates.",
        "[Procurement] Use monthly order-volume tiers to unlock ingredient bulk discounts.",
    ]
    for filler in fillers:
        if len(suggestions) >= 3:
            break
        suggestions.append(filler)
    return suggestions[:5]


def perform_sensitivity_analysis(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    """Sensitivity of net profit to each key parameter (±10% swing).

    sensitivity_analysis lists (parameter name, impact degree) pairs ranked by
    impact degree, highest first; impact = |net(+10%) - net(-10%)| / (2 * max(|base net profit|, 1)).
    """
    base_net = float(analysis_results["net_profit"])
    impacts: List[Tuple[str, float]] = []
    for attribute, _label in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, attribute))
        if base_value != 0:
            high_value = base_value * (1.0 + SENSITIVITY_SHIFT)
            low_value = base_value * (1.0 - SENSITIVITY_SHIFT)
        else:
            high_value = SENSITIVITY_SHIFT * 0.1
            low_value = 0.0
        high_net = _net_profit_with(project, attribute, high_value)
        low_net = _net_profit_with(project, attribute, low_value)
        impact = abs(high_net - low_net) / (2.0 * max(abs(base_net), 1.0))
        impacts.append((attribute, round(impact, 6)))

    suggestions = _build_suggestions(project, analysis_results, impacts)
    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    return {
        "suggestions": suggestions,
        "sensitivity_analysis": ranked,
    }
