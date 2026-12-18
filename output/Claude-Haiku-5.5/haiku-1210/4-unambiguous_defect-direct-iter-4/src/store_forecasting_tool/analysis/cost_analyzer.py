"""Cost structure, profitability, break-even, and sensitivity analysis."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from ..core.benchmarks import INDUSTRY_BENCHMARKS
from ..core.project_models import Project
from .prediction_engine import normalize_categories, predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 60
# (minimum monthly orders, ingredient cost discount) for bulk purchasing.
BULK_INGREDIENT_TIERS = ((9000, 0.05), (6000, 0.03), (3000, 0.01))
# (minimum monthly orders, platform fee reduction) for delivery subsidy threshold.
DELIVERY_SUBSIDY_TIER = (6000, 0.20)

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
    "price_elasticity",
    "category_influence_factor",
)
SENSITIVITY_STEP = 0.10
MAX_SUGGESTIONS = 5


def _safe_ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _tier_discount(monthly_orders: float, tiers: tuple) -> float:
    for threshold, discount in tiers:
        if monthly_orders >= threshold:
            return discount
    return 0.0


def _cost_breakdown(project: Project, daily_orders: float, unit_price: float) -> dict[str, Any]:
    daily = max(float(daily_orders), 0.0)
    monthly_orders = daily * DAYS_PER_MONTH

    bulk_discount = _tier_discount(monthly_orders, BULK_INGREDIENT_TIERS)
    delivery_reduction = (DELIVERY_SUBSIDY_TIER[1]
                          if monthly_orders >= DELIVERY_SUBSIDY_TIER[0] else 0.0)

    ingredient_ratio = float(project.ingredient_cost_ratio) * (1.0 - bulk_discount)
    packaging_ratio = float(project.packaging_cost_ratio)
    commission_ratio = float(project.commission_rate)
    platform_ratio = float(project.platform_fee_rate) * (1.0 - delivery_reduction)

    per_order = {
        "ingredient": unit_price * ingredient_ratio,
        "packaging": unit_price * packaging_ratio,
        "commission": unit_price * commission_ratio,
        "platform_fee": unit_price * platform_ratio,
    }
    variable_per_order = sum(per_order.values())
    contribution_per_order = unit_price - variable_per_order

    monthly_revenue = monthly_orders * unit_price
    variable_monthly = {k: v * monthly_orders for k, v in per_order.items()}
    total_variable = sum(variable_monthly.values())

    depreciation = float(project.initial_investment) / DEPRECIATION_MONTHS
    fixed_monthly = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": depreciation,
    }
    total_fixed = sum(fixed_monthly.values())

    net_profit = monthly_revenue - total_variable - total_fixed
    gross_profit = monthly_revenue - variable_monthly["ingredient"] - variable_monthly["packaging"]

    if float(project.initial_investment) <= 0:
        payback = 0.0
    elif net_profit > 0:
        payback = float(project.initial_investment) / net_profit
    else:
        payback = float("inf")

    if contribution_per_order > 0:
        break_even_monthly = total_fixed / contribution_per_order
    else:
        break_even_monthly = float("inf")
    break_even_daily = break_even_monthly / DAYS_PER_MONTH if math.isfinite(break_even_monthly) \
        else float("inf")

    return {
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "variable_per_order": variable_per_order,
        "contribution_per_order": contribution_per_order,
        "variable_monthly": variable_monthly,
        "total_variable": total_variable,
        "fixed_monthly": fixed_monthly,
        "total_fixed": total_fixed,
        "net_profit": net_profit,
        "gross_profit": gross_profit,
        "payback": payback,
        "break_even_monthly": break_even_monthly,
        "break_even_daily": break_even_daily,
        "ingredient_ratio": ingredient_ratio,
        "platform_ratio": platform_ratio,
        "bulk_discount": bulk_discount,
        "delivery_reduction": delivery_reduction,
    }


def analyze_costs_and_profits(project: Project, prediction_results: dict) -> dict:
    """Analyze fixed/variable costs, margins, net profit, payback, and break-even."""
    daily_orders = float(prediction_results["predicted_daily_orders"])
    subsidy = float(project.platform_subsidy_rate)
    unit_price = float(prediction_results.get(
        "customer_unit_price", float(project.avg_item_price) * (1.0 - subsidy)))

    b = _cost_breakdown(project, daily_orders, unit_price)
    revenue = b["monthly_revenue"]
    monthly_orders = b["monthly_orders"]

    gross_margin = _safe_ratio(b["gross_profit"], revenue)
    net_margin = _safe_ratio(b["net_profit"], revenue)

    cost_ratios = {
        "ingredient_cost_ratio": b["ingredient_ratio"],
        "packaging_cost_ratio": float(project.packaging_cost_ratio),
        "labor_cost_ratio": _safe_ratio(b["fixed_monthly"]["labor"], revenue),
        "rent_cost_ratio": _safe_ratio(b["fixed_monthly"]["rent"], revenue),
        "marketing_cost_ratio": _safe_ratio(b["fixed_monthly"]["marketing"], revenue),
        "commission_rate": float(project.commission_rate),
        "platform_fee_rate": b["platform_ratio"],
    }

    normalized = normalize_categories(project.categories)
    category_contributions = {
        name: {
            "share": share,
            "unit_contribution": b["contribution_per_order"],
            "monthly_contribution": b["contribution_per_order"] * monthly_orders * share,
        }
        for name, share in normalized.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": unit_price,
        "list_item_price": float(project.avg_item_price),
        "monthly_orders": monthly_orders,
        "monthly_revenue": revenue,
        "gross_profit_margin": gross_margin,
        "gross_profit_monthly": b["gross_profit"],
        "variable_cost_per_order": b["variable_per_order"],
        "variable_costs_monthly": b["total_variable"],
        "variable_cost_breakdown": b["variable_monthly"],
        "contribution_per_order": b["contribution_per_order"],
        "contribution_margin_ratio": _safe_ratio(b["contribution_per_order"], unit_price),
        "fixed_costs_monthly": b["total_fixed"],
        "fixed_cost_breakdown": b["fixed_monthly"],
        "net_profit": b["net_profit"],
        "net_profit_margin": net_margin,
        "payback_period_months": b["payback"],
        "break_even_monthly_orders": b["break_even_monthly"],
        "break_even_daily_orders": b["break_even_daily"],
        "cost_ratios": cost_ratios,
        "category_contributions": category_contributions,
        "tier_discounts": {
            "bulk_ingredient_discount": b["bulk_discount"],
            "delivery_platform_fee_reduction": b["delivery_reduction"],
        },
    }


def _suggestion_issues(project: Project, results: dict, top_factor: str | None) -> list[tuple[float, str]]:
    issues: list[tuple[float, str]] = []

    net = float(results["net_profit"])
    if net < 0:
        issues.append((10.0, "Monthly net profit is negative: cut fixed costs (rent, labor, "
                             "marketing) or raise daily order volume before committing capital."))

    gpm = float(results["gross_profit_margin"])
    low = INDUSTRY_BENCHMARKS["gross_profit_margin"][0]
    if gpm < low:
        issues.append(((low - gpm) / low, f"Gross profit margin {gpm:.1%} is below the "
                       f"{low:.0%} benchmark: tighten portion control and renegotiate "
                       "ingredient purchasing."))

    ratio_messages = {
        "ingredient_cost_ratio": "Ingredient cost ratio is high: pursue bulk purchasing agreements "
                                 "or adjust menu pricing.",
        "packaging_cost_ratio": "Packaging cost ratio is high: switch to lower-cost packaging or "
                                "standardize packaging specifications.",
        "labor_cost_ratio": "Labor cost ratio is high: optimize shift scheduling around peak hours.",
        "rent_cost_ratio": "Rent cost ratio is high: renegotiate the lease or review location economics.",
        "marketing_cost_ratio": "Marketing spend is high relative to revenue: shift budget toward "
                                "higher-return channels.",
    }
    bench_keys = {
        "ingredient_cost_ratio": "ingredient_cost_ratio",
        "packaging_cost_ratio": "packaging_cost_ratio",
        "labor_cost_ratio": "labor_cost_ratio",
        "rent_cost_ratio": "rent_cost_ratio",
        "marketing_cost_ratio": "marketing_cost_ratio",
    }
    for ratio_key, message in ratio_messages.items():
        value = float(results["cost_ratios"][ratio_key])
        high = INDUSTRY_BENCHMARKS[bench_keys[ratio_key]][1]
        if value > high:
            issues.append(((value - high) / max(high, 1e-9), f"{message} (current {value:.1%}, "
                           f"benchmark up to {high:.0%})."))

    channel_total = float(project.commission_rate) + float(project.platform_fee_rate)
    if channel_total > 0.25:
        issues.append((channel_total - 0.25, f"Third-party channel costs total {channel_total:.1%} "
                       "of price: encourage direct-channel ordering and membership."))

    payback = float(results["payback_period_months"])
    if payback > INDUSTRY_BENCHMARKS["payback_period_months"][1]:
        shown = "never pays back" if math.isinf(payback) else f"{payback:.1f} months"
        issues.append((2.0, f"Payback period is {shown}, beyond the 36-month benchmark: "
                       "reduce initial investment or improve profit per order."))

    conv_low = INDUSTRY_BENCHMARKS["conversion_rate"][0]
    if float(project.conversion_rate) < conv_low:
        issues.append(((conv_low - project.conversion_rate) / conv_low,
                       f"In-store conversion {project.conversion_rate:.1%} is below "
                       f"{conv_low:.0%}: improve menu presentation, signage, and service."))

    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    if math.isinf(break_even) or predicted < break_even:
        shown = "not reachable" if math.isinf(break_even) else f"{break_even:.1f} orders/day"
        issues.append((3.0, f"Predicted volume {predicted:.1f} orders/day is below break-even "
                       f"({shown})."))

    if float(project.platform_subsidy_rate) > 0.10:
        issues.append((float(project.platform_subsidy_rate) - 0.10,
                       f"Platform subsidy rate {project.platform_subsidy_rate:.0%} erodes unit "
                       "price: limit discounts to high-value campaigns."))

    normalized = normalize_categories(project.categories)
    if normalized:
        top_share = max(normalized.values())
        if len(normalized) < 2 or top_share > 0.6:
            issues.append((top_share - 0.6 if top_share > 0.6 else 0.1,
                           f"Category mix is concentrated (largest share {top_share:.0%}): "
                           "broaden the menu to reduce dependence on one category."))

    if top_factor:
        issues.append((0.01, f"Profit is most sensitive to '{top_factor}': monitor and manage "
                       "this driver closely."))
    return issues


def perform_sensitivity_analysis(project: Project, analysis_results: dict) -> dict:
    """Rank factors by profit elasticity and generate prioritized improvement suggestions."""
    base_profit = float(analysis_results["net_profit"])
    denom = abs(base_profit) if abs(base_profit) > 1e-9 else 1.0

    impacts: list[tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        if base_value == 0:
            impacts.append((factor, 0.0))
            continue
        perturbed = replace(project, **{factor: base_value * (1.0 + SENSITIVITY_STEP)})
        new_prediction = predict_daily_orders(perturbed)
        new_results = analyze_costs_and_profits(perturbed, new_prediction)
        change = (float(new_results["net_profit"]) - base_profit) / denom
        impacts.append((factor, round(change / SENSITIVITY_STEP, 4)))

    impacts.sort(key=lambda item: abs(item[1]), reverse=True)
    top_factor = impacts[0][0] if impacts and impacts[0][1] != 0 else None

    issues = _suggestion_issues(project, analysis_results, top_factor)
    issues = [item for item in issues if item[1]]
    # The generic monitoring note is only used when nothing else needs attention.
    core_issues = [i for i in issues if not i[1].startswith("Profit is most sensitive")]
    if core_issues:
        selected = sorted(core_issues, key=lambda item: item[0], reverse=True)
        count = min(MAX_SUGGESTIONS, max(1, len(selected)))
        suggestions = [message for _, message in selected[:count]]
    else:
        suggestions = [f"Operations are within industry benchmarks; keep monitoring the top "
                       f"sensitivity factor '{top_factor or 'none'}'."]

    return {
        "suggestions": suggestions,
        "sensitivity_analysis": [(name, float(value)) for name, value in impacts],
    }
