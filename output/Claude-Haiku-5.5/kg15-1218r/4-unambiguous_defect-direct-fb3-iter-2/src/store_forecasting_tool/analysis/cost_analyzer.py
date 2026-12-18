"""Cost structure, contribution margin, break-even, profit, payback and sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from typing import Dict, List, Mapping, Tuple

from ..core.project_models import Project
from ..core.validators import BENCHMARKS
from .prediction_engine import predict_daily_orders

DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36
MAX_PAYBACK_MONTHS = 999.0
UNBOUNDED_VALUE = 999999.0
SENSITIVITY_SHOCK = 0.10
MAX_SUGGESTIONS = 5
PAYBACK_TARGET_MONTHS = 24.0

# (monthly order threshold, discount) tiers.
INGREDIENT_BULK_TIERS: List[Tuple[float, float]] = [(0.0, 0.0), (3000.0, 0.03), (6000.0, 0.06)]
# (monthly order threshold, reduction of commission rate) tiers for delivery subsidies.
COMMISSION_SUBSIDY_TIERS: List[Tuple[float, float]] = [(0.0, 0.0), (4500.0, 0.01), (9000.0, 0.02)]

SENSITIVITY_FACTORS = (
    "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
    "packaging_cost_ratio", "commission_rate", "platform_fee_rate", "monthly_rent",
    "monthly_labor_cost", "monthly_marketing_cost", "subsidy_rate", "price_elasticity",
)


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if abs(denominator) > 1e-12 else 0.0


def _tier_value(tiers: List[Tuple[float, float]], volume: float) -> float:
    value = tiers[0][1]
    for threshold, tier_value in tiers:
        if volume >= threshold:
            value = tier_value
    return value


def analyze_costs_and_profits(project: Project, prediction_results: Mapping[str, object]) -> Dict[str, object]:
    """Compute cost structure and profitability KPIs.

    Variable costs: ingredients, packaging, commissions, platform fees.
    Fixed costs: rent, core labor, marketing and equipment depreciation.
    All monetary values are monthly unless stated otherwise. No value is None;
    a store that never pays back reports MAX_PAYBACK_MONTHS.
    """
    daily_orders = max(0.0, float(prediction_results["predicted_daily_orders"]))
    price = float(prediction_results.get("adjusted_price", project.avg_item_price))

    monthly_orders = daily_orders * DAYS_PER_MONTH
    monthly_revenue = monthly_orders * price

    ingredient_discount = _tier_value(INGREDIENT_BULK_TIERS, monthly_orders)
    commission_reduction = _tier_value(COMMISSION_SUBSIDY_TIERS, monthly_orders)

    ingredient_rate = float(project.ingredient_cost_ratio) * (1.0 - ingredient_discount)
    packaging_rate = float(project.packaging_cost_ratio)
    commission_rate = max(0.0, float(project.commission_rate) - commission_reduction)
    platform_rate = float(project.platform_fee_rate)

    variable_rate = ingredient_rate + packaging_rate + commission_rate + platform_rate
    contribution_margin = 1.0 - variable_rate
    contribution_per_order = price * contribution_margin
    gross_profit_margin = 1.0 - (ingredient_rate + packaging_rate)

    monthly_variable_cost = monthly_revenue * variable_rate
    monthly_contribution = monthly_revenue - monthly_variable_cost

    depreciation = _safe_div(float(project.initial_investment), DEPRECIATION_MONTHS)
    fixed_breakdown = {
        "rent": float(project.monthly_rent),
        "labor": float(project.monthly_labor_cost),
        "marketing": float(project.monthly_marketing_cost),
        "depreciation": depreciation,
    }
    fixed_costs = sum(fixed_breakdown.values())

    net_profit = monthly_contribution - fixed_costs

    if contribution_per_order > 1e-9:
        break_even_daily = fixed_costs / (contribution_per_order * DAYS_PER_MONTH)
    else:
        break_even_daily = UNBOUNDED_VALUE

    initial = float(project.initial_investment)
    if net_profit > 0:
        payback = 0.0 if initial <= 0 else min(initial / net_profit, MAX_PAYBACK_MONTHS)
    else:
        payback = MAX_PAYBACK_MONTHS

    cost_ratios = {
        "ingredient": ingredient_rate,
        "packaging": packaging_rate,
        "commission": commission_rate,
        "platform": platform_rate,
        "channel": commission_rate + platform_rate,
        "labor": _safe_div(fixed_breakdown["labor"], monthly_revenue),
        "rent": _safe_div(fixed_breakdown["rent"], monthly_revenue),
        "marketing": _safe_div(fixed_breakdown["marketing"], monthly_revenue),
        "depreciation": _safe_div(depreciation, monthly_revenue),
    }

    total_share = sum(max(0.0, float(v)) for v in project.categories.values()) or 1.0
    category_contribution = {
        name: contribution_per_order * max(0.0, float(share)) / total_share
        for name, share in project.categories.items()
    }

    return {
        "predicted_daily_orders": daily_orders,
        "avg_item_price": price,
        "monthly_orders": monthly_orders,
        "monthly_revenue": monthly_revenue,
        "gross_profit_margin": gross_profit_margin,
        "contribution_margin": contribution_margin,
        "contribution_per_order": contribution_per_order,
        "variable_cost_rate": variable_rate,
        "monthly_variable_cost": monthly_variable_cost,
        "monthly_contribution": monthly_contribution,
        "fixed_costs_monthly": fixed_costs,
        "fixed_cost_breakdown": fixed_breakdown,
        "cost_ratios": cost_ratios,
        "tier_ingredient_discount": ingredient_discount,
        "tier_commission_reduction": commission_reduction,
        "break_even_daily_orders": break_even_daily,
        "net_profit": net_profit,
        "payback_period_months": payback,
        "initial_investment": initial,
        "category_contribution": category_contribution,
    }


def _net_profit(project: Project) -> float:
    prediction = predict_daily_orders(project)
    return float(analyze_costs_and_profits(project, prediction)["net_profit"])


def _build_suggestions(project: Project, current: Mapping[str, object]) -> List[str]:
    """Rule-based issue detection; the number of suggestions adapts to the findings."""
    issues: List[Tuple[int, str]] = []
    net = float(current["net_profit"])
    payback = float(current["payback_period_months"])
    predicted = float(current["predicted_daily_orders"])
    break_even = float(current["break_even_daily_orders"])
    gross = float(current["gross_profit_margin"])
    ratios = current["cost_ratios"]  # type: ignore[index]

    if net < 0:
        issues.append((100, f"Net profit is negative ({net:,.0f} per month); reduce fixed costs "
                            f"or raise order volume and unit price."))
    if break_even < UNBOUNDED_VALUE and predicted < break_even:
        issues.append((90, f"Predicted {predicted:.1f} orders/day is below the break-even of "
                           f"{break_even:.1f}; increase exposure (daily customers) or conversion."))
    if net > 0 and payback > PAYBACK_TARGET_MONTHS:
        issues.append((80, f"Payback period of {payback:.1f} months exceeds the "
                           f"{PAYBACK_TARGET_MONTHS:.0f}-month target; review investment and fixed costs."))
    low, _ = BENCHMARKS["gross_margin"]
    if gross < low:
        issues.append((70, f"Gross profit margin {gross * 100:.1f}% is below the "
                           f"{low * 100:.0f}% benchmark; renegotiate ingredient costs or review pricing."))
    ing_high = BENCHMARKS["ingredient_cost_ratio"][1]
    if float(ratios["ingredient"]) > ing_high:
        issues.append((65, f"Ingredient cost ratio {float(ratios['ingredient']) * 100:.1f}% exceeds "
                           f"{ing_high * 100:.0f}%; pursue bulk purchasing and menu engineering."))
    labor_high = BENCHMARKS["labor_cost_ratio"][1]
    if float(ratios["labor"]) > labor_high:
        issues.append((60, f"Labor cost ratio {float(ratios['labor']) * 100:.1f}% exceeds "
                           f"{labor_high * 100:.0f}%; optimise staffing schedules."))
    rent_high = BENCHMARKS["rent_cost_ratio"][1]
    if float(ratios["rent"]) > rent_high:
        issues.append((55, f"Rent ratio {float(ratios['rent']) * 100:.1f}% exceeds "
                           f"{rent_high * 100:.0f}%; consider lease renegotiation or a smaller footprint."))
    channel_high = BENCHMARKS["channel_cost_ratio"][1]
    if float(ratios["channel"]) > channel_high:
        issues.append((50, f"Channel (commission + platform) cost {float(ratios['channel']) * 100:.1f}% "
                           f"exceeds {channel_high * 100:.0f}%; grow direct-channel orders."))
    conv_low = BENCHMARKS["conversion_rate"][0]
    if float(project.conversion_rate) < conv_low:
        issues.append((45, f"Conversion rate {project.conversion_rate * 100:.1f}% is below "
                           f"{conv_low * 100:.0f}%; improve menu presentation and service speed."))
    mkt_high = BENCHMARKS["marketing_cost_ratio"][1]
    if float(ratios["marketing"]) > mkt_high:
        issues.append((40, f"Marketing ratio {float(ratios['marketing']) * 100:.1f}% exceeds "
                           f"{mkt_high * 100:.0f}%; shift spend toward higher-return channels."))

    issues.sort(key=lambda item: item[0], reverse=True)
    suggestions = [text for _, text in issues[:MAX_SUGGESTIONS]]
    if not suggestions:
        suggestions = ["All key metrics are within benchmarks; maintain the current operating "
                       "structure and monitor performance monthly."]
    return suggestions


def perform_sensitivity_analysis(project: Project, analysis_results: Mapping[str, object]) -> Dict[str, object]:
    """Rank factors by their effect on monthly net profit.

    Each factor is shocked by +/-10% and the net profit is recomputed. The
    reported value is the approximate percent change in net profit per 1%
    change in the factor (elasticity), sorted by absolute magnitude.
    """
    base_net = _net_profit(project)
    denominator = abs(base_net) if abs(base_net) > 1e-9 else 1.0

    ranking: List[Tuple[str, float]] = []
    for factor in SENSITIVITY_FACTORS:
        base_value = float(getattr(project, factor))
        up = _net_profit(replace(project, **{factor: base_value * (1.0 + SENSITIVITY_SHOCK)}))
        down = _net_profit(replace(project, **{factor: base_value * (1.0 - SENSITIVITY_SHOCK)}))
        elasticity = (up - down) / (2.0 * SENSITIVITY_SHOCK) / denominator
        ranking.append((factor, round(elasticity, 4)))
    ranking.sort(key=lambda item: abs(item[1]), reverse=True)

    if "cost_ratios" in analysis_results and "break_even_daily_orders" in analysis_results:
        current: Mapping[str, object] = analysis_results
    else:
        current = analyze_costs_and_profits(project, predict_daily_orders(project))

    return {
        "suggestions": _build_suggestions(project, current),
        "sensitivity_analysis": ranking,
    }
